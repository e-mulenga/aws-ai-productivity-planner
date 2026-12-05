# Landing Zone integration

This repository reads the Landing Zone through `terraform_remote_state` (contract_schema_version "2") and creates only the workload.

| Consumed (never recreated) | Used for |
|---|---|
| `af_south_1.vpc_id`, `vpc_cidr_block`, `private_subnet_ids`, `public_subnet_ids` | Tasks in private subnets, load balancer in public subnets |
| `ecr_repository_urls["shared-applications"]` | The web image (`web-<sha>`) |
| `github_oidc_provider_arn`, `github_oidc_role_arns` | CI and deploy identities. Owned by the Landing Zone. |
| `acm_certificate_arn`, `route53_zone_id`, `route53_domain_name` | HTTPS listener and the application host name (required for sign-in) |
| `bedrock_guardrail_id`, `bedrock_guardrail_version` | ApplyGuardrail on every input and output |
| `monitoring_topic_arn` | Alarm notifications |
| `key_strategy`, `shared_kms_keys` | Table, function environment and log encryption in CMK mode (`data_kms_domain`, `log_kms_domain`) |
| `vpc_interface_endpoints` | Skip endpoints the Landing Zone already provides |

Plan-time guards in `landing_zone.tf` fail with a clear message when the contract version differs, a Region is not approved, the shared ECR key is missing, the certificate or domain is missing, the guardrail is enabled but not exported, `require_cmk` is true but the strategy is aws-managed, a CMK slot is empty, or there are fewer subnets than `az_count`.

## Created here
ECS cluster, web service with execution and task roles, ALB and listener rule with Cognito sign-in, Cognito user pool, client and domain, planner function with its role and log group, DynamoDB history table, optional HTTP API, task security group, alarms, dashboard, and (only when absent) ECR, Logs, S3 and Lambda endpoints.

## Not created here
VPC, NAT, KMS keys, Bedrock guardrails, ECR repositories, the OIDC provider and roles, certificates, hosted zones, Security Hub, GuardDuty, CloudTrail, Config, Identity Center. The test suite fails if any of these appear as a resource.

## Items for the Landing Zone owner
1. **Guardrail export.** Export `bedrock_guardrail_id` and `bedrock_guardrail_version`, and confirm the guardrail exists in af-south-1 (ApplyGuardrail is called there).
2. **Approved-models policy.** Confirm `bedrock_approved_models_policy_arn` (and any SCP) allows Nova 2 Lite through the `eu.` inference profile and the destination Regions it routes to.
3. **Region SCP.** Allow eu-west-1 and the EU destination Regions of the inference profile for Bedrock calls.
4. **Certificate coverage.** The ACM certificate must cover `<app_hostname_prefix>.<route53_domain_name>`.
5. **CMK slots.** `shared_kms_keys` is null for every slot today. Prod with `require_cmk = true` plans only after the Landing Zone exports keys for `ai` and `analytics`, with policies for DynamoDB, Lambda and CloudWatch Logs.
6. **Endpoints export.** No `vpc_interface_endpoints` are exported today, so the endpoints module checks the VPC itself.
7. **GitHub roles.** Add a CI role (trust `refs/heads/main`, ECR push to shared-applications) and a deploy role per environment (trust the GitHub environment). The `pipeline_permission_targets` output lists the ARNs to scope them to.
