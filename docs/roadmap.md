# Roadmap

- Structured model output with `toolChoice` and a JSON schema, replacing text parsing.
- Verify the signed token in the web app as well (defence in depth).
- AWS WAF on the load balancer once the Landing Zone provides a web ACL.
- Application Load Balancer access logs once the Landing Zone has an af-south-1 log bucket.
- Move the function into the pipeline for faster code-only releases.
- Bedrock model invocation logging through the Landing Zone.
- Federated sign-in (Entra) for the user pool.
