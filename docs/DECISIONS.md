# Decisions

## ADR-001 Streamlit on Fargate behind an ALB, not Amplify
The original used Amplify as an app shell around a Streamlit app that ran elsewhere. The Landing Zone already provides the VPC, certificate, DNS and shared image registry, so the web tier runs on ECS Fargate in private subnets behind an ALB. Amplify Hosting would add a second delivery path and a public front end that skips the Landing Zone network.

## ADR-002 Sign-in at the load balancer with Cognito
The ALB `authenticate-cognito` action signs users in before any page is served. Unauthenticated users never reach Streamlit. It needs HTTPS and a stable host name, so the plan fails without the Landing Zone certificate and domain. Identity Center is for workforce access to AWS accounts, not application users, so it is not used here.

## ADR-003 Identity is verified in the function, not trusted from the web tier
The ALB adds a signed token (`x-amzn-oidc-data`, ES256). The web task forwards it and the function verifies the signature, the signer (this ALB's ARN), the expiry and a sanitised key id, then takes the user id from the verified claims. A compromised or buggy web task cannot name another user. Residual risk: see [threat-model.md](threat-model.md).

## ADR-004 Web reaches the function by direct invoke over PrivateLink
The Landing Zone VPC has no NAT. The task role may invoke exactly one function through a Lambda interface endpoint (created only if absent). This replaces the original public API, so the web tier has no internet path at all.

## ADR-005 The function sits outside the VPC
It needs the public Bedrock endpoint in Ireland and the ALB public-key endpoint, and there is no NAT. Putting it in the VPC would need more endpoints and still not reach Ireland. It holds no network position inside the VPC; access is by IAM only.

## ADR-006 The model runs in Ireland through an alias (Ireland rule)
Amazon Nova 2 Lite is not offered in af-south-1 ([regional-availability.md](regional-availability.md)). The function calls the `eu.` cross-Region inference profile in eu-west-1. The `ireland` provider alias scopes the Bedrock permissions. Prompts and plan text leave South Africa for EU Regions on every model call; this is stated in the README and the threat model.

## ADR-007 The Landing Zone guardrail is applied with ApplyGuardrail in af-south-1
The guardrail is consumed from Landing Zone state (id and version) and applied separately to the input and to the model output. Fail closed: if the guardrail call errors, the request is refused. This repository never creates a stand-in guardrail. If the Landing Zone does not export one, the plan fails (`enable_guardrail = false` is the explicit opt-out).

## ADR-008 Per-user history with TTL and a daily limit
Table key is `userId` plus `createdAt#planId`. History is a Query on one partition, never a Scan. `expiresAt` drives TTL (default 90 days). A per-user daily plan limit (default 25) bounds model cost.

## ADR-009 Keys follow the Landing Zone key_strategy
With aws-managed keys the table and log groups use AWS-managed encryption. With CMKs they use the Landing Zone `shared_kms_keys` slots named by `data_kms_domain` (default `ai`) and `log_kms_domain`. `require_cmk` fails a prod plan if the Landing Zone has none. No key is created here.

## ADR-010 The pipeline owns the web task definition and count
Terraform creates the first task definition and service, then ignores `task_definition` and `desired_count`. The function code is packaged and deployed by Terraform (`scripts/tf.sh` runs `scripts/build_lambda.sh` first), so a function change is a Terraform apply, and a web change is a pipeline run.

## ADR-011 Optional HTTP API for programmatic clients
Off by default. When on, an HTTP API with a Cognito JWT authorizer and throttling fronts the same function. The function takes the user from the verified `sub` claim.

## ADR-012 No load balancer access logs
Access logs need an S3 bucket in the load balancer's Region and the Landing Zone log buckets are in us-east-1. Recorded as a Checkov skip. Revisit if the Landing Zone adds an af-south-1 log bucket.

## ADR-013 Two functions, one per entry path (AUTH_MODE)
The same code runs as `planner` (`AUTH_MODE=alb`, invoked by the web task) and, only when the HTTP API is enabled, `planner_api` (`AUTH_MODE=jwt`, invoked only by API Gateway). Each refuses the other path's event shape. Without this, a caller allowed to invoke the web function could forge API Gateway authorizer claims and name any user, which would defeat ADR-003. An unset mode refuses every request.
