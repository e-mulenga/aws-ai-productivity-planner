# ============================================================
# Landing Zone consumption (source of truth).
# This repository never creates VPCs, subnets, NAT, ECR repositories, KMS keys, Bedrock guardrails, the
# GitHub OIDC provider and roles, certificates, DNS zones, CloudTrail, GuardDuty, Security Hub, Config,
# state buckets or Identity Center resources.
# ============================================================

variable "landing_zone_state_bucket" {
  description = "S3 bucket holding the Landing Zone Terraform state"
  type        = string
}

variable "landing_zone_state_key" {
  description = "S3 key of the Landing Zone Terraform state"
  type        = string
}

variable "landing_zone_state_region" {
  description = "Region of the Landing Zone state bucket"
  type        = string
}

variable "expected_landing_zone_contract_version" {
  description = "Landing Zone contract_schema_version this repository was written against"
  type        = string
  default     = "2"
}

variable "environment" {
  description = "dev, test or prod"
  type        = string

  validation {
    condition     = contains(["dev", "test", "prod"], var.environment)
    error_message = "environment must be dev, test or prod."
  }
}

variable "primary_region" {
  description = "Primary Region (Cape Town)"
  type        = string
  default     = "af-south-1"

  validation {
    condition     = var.primary_region == "af-south-1"
    error_message = "Approved primary Region is af-south-1."
  }
}

variable "dr_region" {
  description = "DR Region (Ireland). Also where a service missing in af-south-1 would run, through an ireland provider alias."
  type        = string
  default     = "eu-west-1"

  validation {
    condition     = var.dr_region == "eu-west-1"
    error_message = "Approved DR Region is eu-west-1."
  }
}

variable "project_name" {
  description = "Name prefix for resources"
  type        = string
  default     = "planner"
}

variable "owner" {
  description = "Owning team (tag)"
  type        = string
}

variable "cost_center" {
  description = "Cost centre (tag)"
  type        = string
}

variable "require_cmk" {
  description = "Fail the plan unless the Landing Zone provides customer-managed keys. Set true in prod where governance requires it; dev and test use AWS-managed keys."
  type        = bool
  default     = false
}

variable "data_kms_domain" {
  description = "Landing Zone shared_kms_keys slot used for the DynamoDB table when a CMK is in use. The key policy must allow DynamoDB and the function role."
  type        = string
  default     = "ai"
}

variable "enable_guardrail" {
  description = "Apply the Landing Zone Bedrock guardrail to every input and plan. The plan fails if the Landing Zone does not export one."
  type        = bool
  default     = true
}

variable "log_kms_domain" {
  description = "Landing Zone shared_kms_keys slot used for CloudWatch log groups when a CMK is in use. The key policy must allow the CloudWatch Logs service principal."
  type        = string
  default     = "analytics"
}

data "terraform_remote_state" "landing_zone" {
  backend = "s3"

  config = {
    bucket  = var.landing_zone_state_bucket
    key     = var.landing_zone_state_key
    region  = var.landing_zone_state_region
    encrypt = true
  }
}

data "aws_caller_identity" "current" {}

data "aws_partition" "current" {}

locals {
  lz = data.terraform_remote_state.landing_zone.outputs

  lz_primary = local.lz.af_south_1
  lz_dr      = local.lz.eu_west_1

  account_id  = data.aws_caller_identity.current.account_id
  partition   = data.aws_partition.current.partition
  name_prefix = "${var.project_name}-${var.environment}"

  vpc_id             = local.lz_primary.vpc_id
  vpc_cidr           = local.lz_primary.vpc_cidr_block
  public_subnet_ids  = local.lz_primary.public_subnet_ids
  private_subnet_ids = local.lz_primary.private_subnet_ids

  # Shared ECR: one repository for application images, tagged <service>-<commit>
  ecr_repository_url  = local.lz.ecr_repository_urls["shared-applications"]
  ecr_repository_name = join("/", slice(split("/", local.ecr_repository_url), 1, length(split("/", local.ecr_repository_url))))
  ecr_repository_arn  = "arn:${local.partition}:ecr:${var.primary_region}:${local.account_id}:repository/${local.ecr_repository_name}"

  github_oidc_role_arns = try(local.lz.github_oidc_role_arns, {})
  guardrail_id          = try(local.lz.bedrock_guardrail_id, null)
  guardrail_version     = try(local.lz.bedrock_guardrail_version, null)
  guardrail_arn         = local.guardrail_id == null ? null : "arn:${local.partition}:bedrock:${var.primary_region}:${local.account_id}:guardrail/${local.guardrail_id}"
  monitoring_topic_arn  = try(local.lz.monitoring_topic_arn, null)
  acm_certificate_arn   = try(local.lz.acm_certificate_arn, null)
  route53_zone_id       = try(local.lz.route53_zone_id, null)
  route53_domain_name   = try(local.lz.route53_domain_name, null)

  key_strategy    = local.lz.key_strategy
  use_cmk         = local.key_strategy != "aws-managed"
  shared_kms_keys = local.lz.shared_kms_keys
  log_kms_arn     = local.use_cmk ? try(local.shared_kms_keys[var.log_kms_domain].arn, null) : null
  data_kms_arn    = local.use_cmk ? try(local.shared_kms_keys[var.data_kms_domain].arn, null) : null

  # Interface endpoints the Landing Zone already provides (short or full service names)
  lz_endpoint_services = try(local.lz.vpc_interface_endpoints.af_south_1.service_names, [])

  tags = {
    Project     = "aws-ai-productivity-planner"
    Environment = var.environment
    ManagedBy   = "Terraform"
    Owner       = var.owner
    CostCenter  = var.cost_center
  }
}

# ---- Guardrails: fail the plan when the Landing Zone does not fit ----
resource "terraform_data" "landing_zone_contract" {
  lifecycle {
    precondition {
      condition     = local.lz.contract_schema_version == var.expected_landing_zone_contract_version
      error_message = "Landing Zone contract_schema_version is '${local.lz.contract_schema_version}', expected '${var.expected_landing_zone_contract_version}'."
    }
    precondition {
      condition     = local.lz_primary.region == var.primary_region && local.lz_dr.region == var.dr_region
      error_message = "Landing Zone Regions do not match primary_region/dr_region."
    }
    precondition {
      condition     = contains(keys(local.lz.ecr_repository_urls), "shared-applications")
      error_message = "The Landing Zone does not export the shared-applications ECR repository."
    }
    precondition {
      condition     = local.acm_certificate_arn != null && local.route53_domain_name != null
      error_message = "Sign-in needs HTTPS: the Landing Zone must export acm_certificate_arn and route53_domain_name."
    }
    precondition {
      condition     = !var.enable_guardrail || (local.guardrail_id != null && local.guardrail_version != null)
      error_message = "enable_guardrail is true, but the Landing Zone does not export bedrock_guardrail_id and bedrock_guardrail_version. This repository never creates a guardrail: extend the Landing Zone export or set enable_guardrail = false."
    }
    precondition {
      condition     = !var.require_cmk || local.use_cmk
      error_message = "require_cmk is true, but the Landing Zone key_strategy is 'aws-managed'. This repository never creates keys: extend the Landing Zone export."
    }
    precondition {
      condition     = !local.use_cmk || (local.log_kms_arn != null && local.data_kms_arn != null)
      error_message = "key_strategy is CMK but shared_kms_keys has no arn for '${var.log_kms_domain}' (log_kms_domain) or '${var.data_kms_domain}' (data_kms_domain)."
    }
    precondition {
      condition     = length(local.private_subnet_ids) >= var.az_count && length(local.public_subnet_ids) >= var.az_count
      error_message = "The Landing Zone VPC has fewer subnets than az_count."
    }
  }
}
