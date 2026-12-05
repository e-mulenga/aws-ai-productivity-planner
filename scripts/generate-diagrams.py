#!/usr/bin/env python3
"""Generate architecture/diagrams/*.png (pip install diagrams; needs graphviz `dot`).

Colour convention:
  blue  = consumed from the AWS Enterprise Landing Zone (read via remote state, never recreated)
  amber = created by this repository
  green = disaster recovery
"""
import os
from diagrams import Diagram, Cluster, Edge
from diagrams.aws.compute import Fargate, ECS, Lambda
from diagrams.aws.network import APIGateway, ELB, VPC, Endpoint, Route53, InternetGateway, PrivateSubnet, PublicSubnet
from diagrams.aws.security import KMS, IAMRole, IAM, CertificateManager, Cognito
from diagrams.aws.database import Dynamodb
from diagrams.aws.ml import Bedrock
from diagrams.aws.management import Cloudwatch, Organizations, SystemsManager
from diagrams.aws.integration import SNS
from diagrams.aws.storage import S3
from diagrams.aws.general import Users
from diagrams.aws.devtools import Codebuild
from diagrams.onprem.vcs import Github
from diagrams.onprem.ci import GithubActions
from diagrams.aws.compute import ECR

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "architecture", "diagrams")
os.makedirs(OUT, exist_ok=True)
LZ = {"bgcolor": "#E8F0FE", "pencolor": "#1A73E8", "style": "rounded", "fontsize": "13"}
NEW = {"bgcolor": "#FFF4E0", "pencolor": "#FF9900", "style": "rounded", "fontsize": "13"}
DR = {"bgcolor": "#EAF7EA", "pencolor": "#2E7D32", "style": "rounded", "fontsize": "13"}
G = {"fontsize": "20", "pad": "0.5", "nodesep": "0.6", "ranksep": "0.9"}


def d(name, title, direction="LR"):
    return Diagram(title, filename=os.path.join(OUT, name), show=False, direction=direction, graph_attr=G, outformat="png")


with d("executive-architecture", "AI Productivity Planner - Executive view"):
    users = Users("Signed-in users")
    dev = Github("Developers\npush to main")
    with Cluster("Landing Zone (consumed)", graph_attr=LZ):
        lz = Organizations("Network, shared ECR, guardrail,\nDNS, certificate, OIDC roles, alerts")
    with Cluster("af-south-1 (created)", graph_attr=NEW):
        auth = Cognito("Sign-in")
        web = Fargate("Streamlit web")
        fn = Lambda("Planner function")
        db = Dynamodb("Plan history\n(TTL)")
    with Cluster("eu-west-1 (model only)", graph_attr=DR):
        model = Bedrock("Amazon Nova 2 Lite")
    users >> auth >> web >> fn >> db
    fn >> Edge(label="plan request") >> model
    dev >> Edge(label="pipeline") >> web
    lz - Edge(style="dotted") - web

with d("landing-zone-integration", "Landing Zone integration: consumed vs created"):
    with Cluster("Landing Zone (consumed - never recreated)", graph_attr=LZ):
        net = VPC("VPC, private and\npublic subnets")
        ecr = ECR("Shared ECR\nshared-applications")
        oidc = IAM("GitHub OIDC\nprovider and roles")
        dns = Route53("Hosted zone")
        acm = CertificateManager("ACM certificate")
        gr = Bedrock("Bedrock guardrail\n(id and version)")
        sns = SNS("Monitoring topic")
        state = S3("Remote state\n(contract_schema_version 2)")
    with Cluster("This repository (created)", graph_attr=NEW):
        clu = ECS("ECS cluster")
        alb = ELB("ALB with\nCognito sign-in")
        svc = Fargate("Web service")
        fn = Lambda("Planner function")
        ddb = Dynamodb("History table")
        ep = Endpoint("Endpoints if the\nVPC lacks them")
    state >> Edge(label="terraform_remote_state") >> clu
    net >> svc
    net >> alb
    net >> ep
    acm >> alb
    dns >> alb
    ecr >> svc
    gr >> Edge(label="ApplyGuardrail") >> fn
    sns << Edge(label="alarms") << svc
    fn >> ddb

with d("identity-and-request-flow", "Core mechanism: signed identity from the load balancer to the function", direction="TB"):
    user = Users("1. Browser")
    cog = Cognito("2. Cognito\nhosted sign-in")
    alb = ELB("3. ALB authenticates,\nadds x-amzn-oidc-data\n(signed, ES256)")
    web = Fargate("4. Streamlit reads the\nheader, never trusts it")
    ep = Endpoint("5. Lambda interface\nendpoint (PrivateLink)")
    fn = Lambda("6. Function verifies signature,\nsigner ARN and expiry,\nthen takes userId")
    gr = Bedrock("7. Guardrail on input\nand output (fail closed)")
    mdl = Bedrock("8. Nova 2 Lite\n(EU profile)")
    db = Dynamodb("9. Plan stored under\nthis user only")
    user >> cog >> alb >> web >> ep >> fn
    fn >> gr
    fn >> mdl
    fn >> db

with d("ci-cd-flow", "CI/CD flow: pull request to production"):
    gh = Github("Pull request\nor push to main")
    with Cluster("GitHub Actions", graph_attr=NEW):
        t = GithubActions("Unit tests\nBandit, pip-audit")
        b = GithubActions("Docker build\nTrivy image scan")
        p = GithubActions("Push\nweb-<sha>")
    with Cluster("Landing Zone (consumed)", graph_attr=LZ):
        ecr = ECR("Shared ECR")
    with Cluster("Environments (approval gates)", graph_attr=NEW):
        e1 = ECS("dev")
        e2 = ECS("test")
        e3 = ECS("prod")
    gh >> t >> b >> p >> ecr
    p >> Edge(label="LZ OIDC deploy role") >> e1 >> Edge(label="approve") >> e2 >> Edge(label="approve") >> e3

with d("security-architecture", "Security architecture"):
    net = Users("Internet")
    with Cluster("Public subnets", graph_attr=NEW):
        alb = ELB("ALB: TLS 1.3 policy,\nsign-in before any page,\ninvalid headers dropped")
    with Cluster("Private subnets - no NAT, no public IP", graph_attr=NEW):
        sg = Fargate("Tasks: read-only root,\nnon-root user,\nonly lambda:InvokeFunction\non one function")
        ep = Endpoint("ECR, Logs, S3,\nLambda endpoints")
    with Cluster("Function (least privilege)", graph_attr=NEW):
        fn = Lambda("Scoped Bedrock, guardrail,\nDynamoDB, own logs")
    with Cluster("Landing Zone (consumed)", graph_attr=LZ):
        ci = IAMRole("CI role:\nmain branch, ECR push")
        dp = IAMRole("Deploy role:\nenvironment, ECS update")
        kms = KMS("Key strategy\n(aws-managed or CMK)")
    net >> alb >> sg >> ep >> fn
    ci - Edge(style="dotted") - dp
    kms - Edge(style="dotted") - fn

with d("disaster-recovery-diagram", "Disaster recovery: rebuild in Ireland from the same code"):
    with Cluster("af-south-1 (primary)", graph_attr=NEW):
        prim = Fargate("Web and function")
        img = ECR("Shared ECR images")
        tbl = Dynamodb("History table\n(PITR)")
    with Cluster("eu-west-1 (DR)", graph_attr=DR):
        dr = Fargate("Same stack,\nzero tasks until failover")
        dimg = ECR("Images pushed on\nfailover")
    dns = Route53("Landing Zone\nhosted zone")
    dns >> Edge(label="serves") >> prim
    dns >> Edge(label="record switch", style="dashed", color="#2E7D32") >> dr
    img >> Edge(label="re-run the pipeline\nagainst eu-west-1", style="dashed") >> dimg
    tbl >> Edge(label="restore from PITR", style="dashed") >> dr

with d("regional-placement", "Regional placement (Ireland rule)"):
    with Cluster("af-south-1 - primary", graph_attr=NEW):
        a = ECS("ECS and Fargate")
        b = ELB("ALB and Cognito")
        f = Lambda("Planner function")
        g = Bedrock("Guardrail check\n(ApplyGuardrail)")
        t = Dynamodb("History table")
    with Cluster("eu-west-1 - model Region (ireland alias)", graph_attr=DR):
        m = Bedrock("Nova 2 Lite via\neu. inference profile")
    with Cluster("us-east-1 - Landing Zone logging", graph_attr=LZ):
        l = S3("Log buckets")
    a - b
    a >> f
    f >> g
    f >> t
    f >> Edge(label="prompt and plan text\nleave South Africa", color="#2E7D32") >> m
    f - Edge(style="dotted") - l

with d("network-architecture", "Network architecture"):
    net = Users("Internet")
    with Cluster("Landing Zone VPC (consumed)", graph_attr=LZ):
        with Cluster("Public subnets", graph_attr=NEW):
            alb = ELB("ALB")
        with Cluster("Private subnets", graph_attr=NEW):
            f = Fargate("Fargate tasks")
        with Cluster("Endpoints (only if missing)", graph_attr=NEW):
            ep = Endpoint("ECR api, ECR dkr,\nLogs, Lambda,\nS3 gateway")
    fn = Lambda("Planner function\n(outside the VPC)")
    net >> alb >> f >> ep >> fn
