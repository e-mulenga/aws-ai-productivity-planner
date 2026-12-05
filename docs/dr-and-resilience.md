# DR and resilience

| Component | Resilience | Recovery |
|---|---|---|
| Web service | Two Availability Zones in prod, autoscaling on CPU, deployment circuit breaker with rollback | Pipeline redeploys the last good image |
| Load balancer and Cognito | Regional, multi-AZ managed services | Re-apply Terraform |
| Planner function | Managed, multi-AZ | Terraform apply rebuilds the package |
| History table | Point-in-time recovery, deletion protection in prod | Restore to a new table, then repoint `TABLE_NAME` through Terraform |
| Model | Cross-Region inference profile spreads load across EU Regions | Throttling returns 502 to the user; retry |

## Regional failover (Ireland)
Same code, second environment in eu-west-1 with its own Landing Zone state: apply Terraform with `primary_region` changed once the Landing Zone approves it, run the pipeline against that Region, then switch the Route 53 record. The Cognito user pool is regional, so users are re-created in the DR pool. RPO for history is the PITR window; RTO is the time to apply, deploy and switch DNS.

## Not covered
Cognito users are not replicated across Regions.
