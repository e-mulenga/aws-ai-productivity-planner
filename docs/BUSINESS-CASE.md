# Business case

## Problem
People with long, messy task lists lose time deciding what to do first. A plan that fits the time they have, with a clear first step, removes that decision. The original FocusFlow-AI proved the idea. It had no sign-in, an open API, a history page that showed every user's plans and a model call with no content checks, so it could not be offered to real users.

## Outcome
A signed-in planner where each person sees only their own history, every request passes the organisation's Bedrock guardrail, and the whole workload sits inside the Landing Zone's network, certificates, DNS, image registry and pipeline identity. It is deployable to dev, test and prod from one repository.

## Value
| Area | Result |
|---|---|
| Security | Sign-in enforced by the load balancer; per-user data; guardrail on input and output; least-privilege roles |
| Cost | Pay-per-request table and function; one small Fargate task per environment; endpoints created only when missing |
| Time to deploy | One Terraform root, shared tfvars, one pipeline for the web image |
| Reuse | Landing Zone state is the single source of truth; nothing is duplicated |

## Cost drivers
The Fargate task and the interface endpoints (hourly) are the fixed cost. Model tokens, Lambda and DynamoDB scale with use. `daily_plan_limit` caps spend per user. See [finops-and-kms.md](finops-and-kms.md).
