# Design issues resolved

Issues found in the original FocusFlow-AI and in fitting it to the Landing Zone.

| Issue | Resolution |
|---|---|
| API Gateway had `*` CORS and no authentication | Users sign in at the load balancer. The web tier calls the function privately. The optional API uses a Cognito JWT authorizer, no CORS and throttling. |
| History used a global `Scan`, so every user saw every plan | Table keyed by `userId`; history is a Query on the caller's partition only. |
| `planId` alone was the key, with no owner and no expiry | Composite key, TTL attribute `expiresAt`, point-in-time recovery. |
| No content controls on prompts or output | Landing Zone guardrail applied to input and output, fail closed. Brain dump wrapped in `<brain_dump>` and treated as data. |
| The Lambda logged a preview of model output | Logs carry event names, ids and sizes only. Never user text or model text. |
| Model hard-wired to us-east-1 | Nova 2 Lite through the `eu.` inference profile in eu-west-1 via the `ireland` alias (Ireland rule). |
| Amplify app shell plus a separately hosted Streamlit app | One Streamlit image on Fargate in the Landing Zone network. |
| Third-party font import in the page | System font stacks only. |
| Provider `~> 5.0`, us-east-1, own state | Provider `>= 6.27.0, < 7.0`, af-south-1, Landing Zone remote state (contract "2") with plan-time preconditions. |
| Container ran as root with a writable filesystem | Non-root user 10001, read-only root filesystem, writable `/tmp` volume only. |
| Fargate has no NAT in the Landing Zone | ECR, Logs, S3 and Lambda endpoints, created only when missing. |
| The ALB must call Cognito and there is no NAT for it | The ALB security group allows outbound HTTPS (a documented requirement of the authenticate action). |
| Missing Landing Zone exports (guardrail, CMKs, endpoints) | Preconditions fail the plan with a clear message; nothing is created as a stand-in. See [landing-zone-integration.md](landing-zone-integration.md). |
