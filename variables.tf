variable "az_count" {
  description = "Availability Zones used for tasks, load balancer and endpoints (1 for dev and test, 2 for prod)"
  type        = number
  default     = 2

  validation {
    condition     = var.az_count >= 1 && var.az_count <= 2
    error_message = "az_count must be 1 or 2 (the Landing Zone VPC has two zones)."
  }
}

# ---------------------------------------------------------------- web (Streamlit on Fargate)
variable "web_cpu" {
  description = "Fargate CPU units for the web task"
  type        = number
  default     = 512
}

variable "web_memory" {
  description = "Fargate memory (MiB) for the web task"
  type        = number
  default     = 1024
}

variable "web_min_count" {
  description = "Minimum web tasks"
  type        = number
  default     = 1
}

variable "web_max_count" {
  description = "Maximum web tasks"
  type        = number
  default     = 3
}

variable "initial_desired_count" {
  description = "Desired task count when the service is first created. 0 means the first pipeline deploy starts it (the pipeline owns image and count afterwards)."
  type        = number
  default     = 0
}

variable "initial_image_tag" {
  description = "Image tag used by the first task definition (web-<tag>). The pipeline registers real revisions."
  type        = string
  default     = "bootstrap"
}

variable "task_cpu_architecture" {
  description = "Fargate CPU architecture. X86_64 is the default because Graviton availability in af-south-1 is not assumed (docs/regional-availability.md)."
  type        = string
  default     = "X86_64"

  validation {
    condition     = contains(["X86_64", "ARM64"], var.task_cpu_architecture)
    error_message = "task_cpu_architecture must be X86_64 or ARM64."
  }
}

variable "app_hostname_prefix" {
  description = "Host name prefix under the Landing Zone domain (for example planner-dev). Required: sign-in needs a stable HTTPS host name."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9]([a-z0-9-]{0,40}[a-z0-9])?$", var.app_hostname_prefix))
    error_message = "app_hostname_prefix must be a lower-case DNS label."
  }
}

variable "alb_deletion_protection" {
  description = "Protect the load balancer from deletion"
  type        = bool
  default     = false
}

variable "create_vpc_endpoints" {
  description = "Create the ECR, CloudWatch Logs, S3 and Lambda endpoints the tasks need (the Landing Zone has no NAT). Existing endpoints are detected and skipped."
  type        = bool
  default     = true
}

variable "container_insights" {
  description = "Enable ECS Container Insights (adds CloudWatch cost)"
  type        = bool
  default     = false
}

variable "log_retention_days" {
  description = "CloudWatch Logs retention for task and function logs"
  type        = number
  default     = 30
}

variable "enable_alarms" {
  description = "Create alarms that notify the Landing Zone platform topic"
  type        = bool
  default     = true
}

variable "alarm_5xx_threshold" {
  description = "Target 5xx responses in five minutes that raise the alarm"
  type        = number
  default     = 10
}

# ---------------------------------------------------------------- planner function and model
variable "bedrock_model_id" {
  description = "Cross-Region inference profile for Amazon Nova 2 Lite. The EU profile routes inside the EU (docs/regional-availability.md)."
  type        = string
  default     = "eu.amazon.nova-2-lite-v1:0"

  validation {
    condition     = can(regex("^eu\\.", var.bedrock_model_id))
    error_message = "Use an eu. inference profile: the model runs in Ireland through the ireland provider alias."
  }
}

variable "bedrock_destination_regions" {
  description = "Regions the EU inference profile may route to. Used to scope bedrock:InvokeModel on the underlying foundation model. Check the AWS docs for the profile's current destinations."
  type        = list(string)
  default     = ["eu-west-1", "eu-west-3", "eu-north-1", "eu-central-1", "eu-south-1", "eu-south-2", "eu-west-2"]
}

variable "bedrock_foundation_model_id" {
  description = "Foundation model behind the inference profile"
  type        = string
  default     = "amazon.nova-2-lite-v1:0"
}

variable "lambda_memory_mb" {
  description = "Planner function memory"
  type        = number
  default     = 512
}

variable "lambda_timeout_seconds" {
  description = "Planner function timeout. Keep it above the model call and guardrail time."
  type        = number
  default     = 60
}

variable "lambda_reserved_concurrency" {
  description = "Reserved concurrency for the planner function. null leaves it unreserved: a new account's low concurrency limit can reject a reservation."
  type        = number
  default     = null
}

variable "lambda_architecture" {
  description = "Function architecture. Must match scripts/build_lambda.sh (default x86_64)."
  type        = string
  default     = "x86_64"

  validation {
    condition     = contains(["x86_64", "arm64"], var.lambda_architecture)
    error_message = "lambda_architecture must be x86_64 or arm64."
  }
}

variable "max_tasks_chars" {
  description = "Maximum size of one brain dump"
  type        = number
  default     = 4000
}

variable "daily_plan_limit" {
  description = "Plans one user may generate per day"
  type        = number
  default     = 25
}

variable "history_limit" {
  description = "Plans returned by the history page"
  type        = number
  default     = 20
}

variable "retention_days" {
  description = "Days a plan is kept before DynamoDB TTL removes it"
  type        = number
  default     = 90
}

variable "alb_key_url_template" {
  description = "Where the function fetches the ALB public key (kid is substituted). Default is the AWS documented endpoint; override if af-south-1 differs."
  type        = string
  default     = ""
}

# ---------------------------------------------------------------- data
variable "enable_pitr" {
  description = "Point-in-time recovery for the history table"
  type        = bool
  default     = true
}

variable "table_deletion_protection" {
  description = "Deletion protection for the history table"
  type        = bool
  default     = false
}

# ---------------------------------------------------------------- Cognito
variable "cognito_callback_extra_urls" {
  description = "Extra callback URLs (not normally needed: the ALB callback is derived)"
  type        = list(string)
  default     = []
}

variable "cognito_allow_self_signup" {
  description = "Let users register themselves. False means an administrator creates users."
  type        = bool
  default     = false
}

variable "cognito_deletion_protection" {
  description = "Deletion protection for the user pool"
  type        = bool
  default     = false
}

# ---------------------------------------------------------------- optional programmatic API
variable "enable_http_api" {
  description = "Create an HTTP API with a Cognito JWT authorizer for programmatic clients"
  type        = bool
  default     = false
}

variable "api_throttle_rate" {
  description = "HTTP API steady-state requests per second"
  type        = number
  default     = 5
}

variable "api_throttle_burst" {
  description = "HTTP API burst"
  type        = number
  default     = 10
}
