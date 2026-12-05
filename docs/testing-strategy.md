# Testing strategy

| Layer | Where | What |
|---|---|---|
| Backend unit tests | `backend/tests` | Identity (forged, expired, wrong signer, wrong algorithm, key-id injection), guardrail, repository, handler paths including daily limit, direct invoke and error codes |
| Frontend unit tests | `frontend/tests` | Lambda client, error handling |
| Posture tests | `tests/test_posture.py` | Provider pins, contract version, approved Regions, nothing Landing-Zone-owned recreated, sign-in and scoping, non-root image, docs and diagrams, encryption and author sections |
| Deploy tool tests | `tests/test_deploy_service.py` | Task definition rendering, rollout and rollback |
| Terraform | CI | `terraform fmt -check`, `terraform validate` without credentials |
| Security | CI | tfsec, Checkov, gitleaks, Bandit, pip-audit, Trivy (filesystem and image) |

Run all local checks with `scripts/validate.sh`. Backend and frontend tests use fake clients, so no AWS access is needed.
