# Regional availability

Checked 2026-12-04 against AWS documentation. Re-check before each deployment: availability changes.

| Service | af-south-1 | Where it runs here |
|---|---|---|
| ECS and Fargate, ALB, ECR, CloudWatch | Available | af-south-1 |
| Cognito user pools (ALB authenticate action) | Available | af-south-1 |
| Lambda, DynamoDB, X-Ray | Available | af-south-1 |
| API Gateway HTTP API | Available | af-south-1 |
| Bedrock ApplyGuardrail | Available (guardrail must exist in this Region, see Landing Zone items) | af-south-1 |
| Amazon Nova 2 Lite model | Not offered | eu-west-1 through the `eu.amazon.nova-2-lite-v1:0` profile (Ireland rule) |

## Ireland rule
The `ireland` provider alias (region from `dr_region`) exists for the model permissions. The function calls the EU inference profile; Bedrock routes within EU Regions, so the request may be served from any destination Region in the profile (`bedrock_destination_regions`).

## Data location
Prompt and plan text leave South Africa for EU Regions on each model call. History stays in af-south-1. If that is not acceptable for a workload, do not deploy it, or switch to a model offered in af-south-1 when one is available.

## To check on first deploy
- Fargate Graviton (ARM64) and Lambda arm64 in af-south-1. Defaults are x86_64.
- The ALB public-key endpoint for af-south-1. `alb_key_url_template` overrides the default.
