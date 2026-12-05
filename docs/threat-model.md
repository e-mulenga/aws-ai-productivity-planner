# Threat model

| Threat | Control |
|---|---|
| Anonymous access | ALB `authenticate-cognito` before any page; self sign-up off by default; MFA optional per user |
| A user reads another user's plans | Identity comes from the verified token; history is a Query on that user's partition |
| Forged or replayed identity header | Function checks the ES256 signature, signer ARN (this ALB), expiry, and restricts the key id before fetching the key. Direct invoke needs IAM, held only by the web task role |
| A caller with invoke rights names a user by faking API Gateway claims | `AUTH_MODE`: the web function refuses that event shape; only API Gateway may invoke the JWT function; an unset mode refuses everything |
| Compromised web task | Task role has only `lambda:InvokeFunction` on one function; no Bedrock, DynamoDB or Cognito access; read-only root filesystem; non-root |
| Prompt injection | Brain dump wrapped in `<brain_dump>` and declared data; guardrail on input and output; model output parsed as JSON and validated |
| Harmful or sensitive content | Landing Zone guardrail, fail closed |
| Cost abuse | Daily per-user limit, input size limit, optional API throttling, reserved concurrency (optional) |
| Data leakage in logs | Logs hold event names, ids and sizes only |
| Over-broad IAM | Named ARNs only; Bedrock on one inference profile and its foundation models with an inference-profile condition |
| Supply chain | Pinned dependencies, pip-audit, Bandit, Trivy, Checkov, tfsec, gitleaks |
| Stolen CI credentials | No stored AWS keys; Landing Zone OIDC roles |

## Residual risks
1. **Token verification sits in the function, not the web app.** A compromised web task could replay a captured token until it expires (default 60 minutes). Mitigation: short token validity, one function permission.
2. **The key endpoint depends on internet reachability from the function.** Keys are cached per container. If the endpoint is unreachable the request is refused.
3. **Model output is parsed from text.** Validation rejects malformed plans. Roadmap: structured output with `toolChoice`.
4. **Cognito Essentials tier** has no adaptive authentication or compromised-credential checks.
5. **Cross-Region model calls.** Content leaves South Africa for EU Regions.
6. **Open check items** for the Landing Zone owner are in [landing-zone-integration.md](landing-zone-integration.md).
