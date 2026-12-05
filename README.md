# aws-ai-productivity-planner

A signed-in AI task planner. People paste a messy list of tasks and get a prioritised, time-boxed plan with a focus tip. A Streamlit web app runs on ECS Fargate in the AWS Enterprise Landing Zone, behind an application load balancer that signs users in with Amazon Cognito. A Lambda function checks the user's identity, applies the Landing Zone's Bedrock guardrail, calls Amazon Nova 2 Lite and stores each person's history in DynamoDB. Terraform only.

![Executive view](architecture/diagrams/executive-architecture.png)

## What it builds

- ECS cluster and a Streamlit Fargate service in the Landing Zone's private subnets: no public IPs, no NAT, non-root, read-only root filesystem.
- Application load balancer with HTTPS (Landing Zone certificate), Route 53 alias, and Cognito sign-in before any page is served.
- Cognito user pool, client and hosted domain. Self sign-up is off by default.
- Planner Lambda function with a role scoped to named resources: one inference profile, one guardrail, one table, its own logs.
- DynamoDB history table keyed per user, with TTL, point-in-time recovery and encryption following the Landing Zone key strategy.
- Optional HTTP API with a Cognito JWT authorizer and throttling for programmatic clients.
- ECR, CloudWatch Logs, S3 and Lambda endpoints, only when the Landing Zone or VPC does not already have them.
- Autoscaling, alarms to the Landing Zone monitoring topic, and a CloudWatch dashboard.

## How identity works

![Identity and request flow](architecture/diagrams/identity-and-request-flow.png)

The load balancer authenticates the user and adds a signed token. The web app forwards it and never trusts it. The function verifies the ES256 signature, the signer (this load balancer), and the expiry, and only then takes the user id. History is read by Query on that user's partition, so no one can list another person's plans. The web task's only AWS permission is to invoke that one function.

## Landing Zone integration

![Landing Zone integration](architecture/diagrams/landing-zone-integration.png)

Reads the Landing Zone through remote state (contract_schema_version "2") and creates only the workload. It does not create a VPC, NAT, KMS key, ECR repository, Bedrock guardrail, OIDC provider, certificate or hosted zone. Missing Landing Zone exports fail the plan with a clear message. Details and the items for the Landing Zone owner are in [docs/landing-zone-integration.md](docs/landing-zone-integration.md).

## Regions and data

![Regional placement](architecture/diagrams/regional-placement.png)

Primary af-south-1, DR eu-west-1. Amazon Nova 2 Lite is not offered in af-south-1, so the function calls the `eu.` inference profile in Ireland through an `ireland` provider alias. **Prompt and plan text leave South Africa for EU Regions on every model call.** History, sign-in and the guardrail check stay in af-south-1. See [docs/regional-availability.md](docs/regional-availability.md).

## Encryption

Dev/Test use AWS-managed keys, Prod uses CMK where governance requires, following the LZ key_strategy.

## Security

![Security architecture](architecture/diagrams/security-architecture.png)

Guardrail on input and output (fail closed), the brain dump treated as data, per-user daily limit, logs without user text, least-privilege roles, and CI scanning with tfsec, Checkov, gitleaks, Bandit, pip-audit and Trivy. Residual risks are listed in [docs/threat-model.md](docs/threat-model.md).

![Network architecture](architecture/diagrams/network-architecture.png)

## Pipeline

![CI/CD flow](architecture/diagrams/ci-cd-flow.png)

| Stage | What happens |
|---|---|
| Pull request | Backend and web unit tests, Bandit, image build, Trivy image scan. No AWS access. |
| Main | Same checks, then push `web-<sha>` to the shared ECR repository using the Landing Zone CI role. |
| dev, test, prod | `deploy.yml` assumes the Landing Zone deploy role for the environment, registers a new task definition and updates the web service. A failed rollout is restored to the previous task definition. |

The planner function is packaged and deployed by Terraform, so a function change is `scripts/tf.sh <env> apply`.

## Resilience

![Disaster recovery](architecture/diagrams/disaster-recovery-diagram.png)

## Layout

```
provider.tf landing_zone.tf variables.tf data.tf main.tf auth.tf lambda.tf dynamodb.tf api.tf outputs.tf
modules/{alb,service,endpoints,observability}
backend/        planner function, shared code and unit tests
frontend/       Streamlit app, Dockerfile, unit tests
scripts/        tf.sh, build_lambda.sh, deploy_service.py, validate.sh, generate-diagrams.py
environments/   common.tfvars.example (shared) and dev, test, prod *.example files
.github/workflows/   ci, security, pipeline, deploy
tests/          posture and deploy-tool tests
```

## Deploy

```bash
# copy environments/common.tfvars.example and environments/dev/{backend.hcl,terraform.tfvars}.example to their names
# without .example, then fill in the Landing Zone values
scripts/tf.sh dev init
scripts/tf.sh dev plan
scripts/tf.sh dev apply
```

Then follow [docs/runbook.md](docs/runbook.md) to set the GitHub variables, push the first image and create users. Run `scripts/validate.sh` before a pull request; CI runs `terraform validate` without credentials.

## Docs

[Business case](docs/BUSINESS-CASE.md) · [Decisions](docs/DECISIONS.md) · [Issues resolved](docs/ISSUES-RESOLVED.md) · [Landing Zone integration](docs/landing-zone-integration.md) · [Regional availability](docs/regional-availability.md) · [FinOps and KMS](docs/finops-and-kms.md) · [Threat model](docs/threat-model.md) · [DR and resilience](docs/dr-and-resilience.md) · [Testing](docs/testing-strategy.md) · [Roadmap](docs/roadmap.md) · [Runbook](docs/runbook.md)

Related: `aws-enterprise-landing-zone-terraform` (the Landing Zone), `aws-genai-rag-knowledge-assistant`, `aws-bedrock-agentic-ai-platform`, `aws-microservices-cicd-platform`.

## Licence

MIT, see [LICENSE](LICENSE).

---

## 👤 Author

**Emmanuel Mulenga** — Multi-Cloud Engineer
- 🌐 [![LinkedIn](https://img.shields.io/badge/LinkedIn-0A66C2?style=flat&logo=linkedin&logoColor=white)](https://www.linkedin.com/in/emmanuel-mulenga)
- 💻 [![GitHub Profile](https://img.shields.io/badge/GitHub-e--mulenga-181717?style=flat&logo=github)](https://github.com/e-mulenga)

---
