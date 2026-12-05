# FinOps and KMS

## Encryption
Dev/Test use AWS-managed keys, Prod uses CMK where governance requires, following the LZ key_strategy.

Table, function environment variables and log groups use the Landing Zone key slots only when `key_strategy` is not `aws-managed`. This repository never creates a key. `require_cmk` fails the plan when the Landing Zone has none. Key policies must allow DynamoDB, Lambda and the CloudWatch Logs service principal.

## Cost drivers
| Item | Behaviour | Control |
|---|---|---|
| Fargate task | Hourly, always on | `web_cpu`, `web_memory`, `web_min_count`; dev and test `az_count = 1` |
| Interface endpoints (ECR api, dkr, Logs, Lambda) | Hourly per Availability Zone | Created only when missing; one AZ in dev and test |
| Application load balancer | Hourly plus LCUs | One per environment |
| Cognito | Essentials tier, per monthly active user | Self sign-up off by default |
| Model tokens | Per request | `daily_plan_limit`, `max_tasks_chars`, Nova 2 Lite |
| Guardrail | Per text unit, twice per request | Input size limit |
| Lambda, DynamoDB | Per request | Pay per request; TTL removes old plans |
| CloudWatch | Ingestion and retention | `log_retention_days`, Container Insights off |

Tags `Project`, `Environment`, `Owner`, `CostCenter` come from the provider's default tags.
