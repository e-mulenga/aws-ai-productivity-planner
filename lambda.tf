# ---------------------------------------------------------------- planner function
# Not attached to the VPC: it needs the public Bedrock and ALB key endpoints and the Landing Zone has no NAT.
# It is reached by direct invoke from the web task (through the Lambda interface endpoint) and, optionally,
# through the HTTP API.

data "archive_file" "planner" {
  type        = "zip"
  source_dir  = "${path.module}/.build/lambda"
  output_path = "${path.module}/.build/planner.zip"
}

resource "aws_cloudwatch_log_group" "planner" {
  name              = "/aws/lambda/${local.name_prefix}-planner"
  retention_in_days = var.log_retention_days
  kms_key_id        = local.log_kms_arn
}

data "aws_iam_policy_document" "lambda_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "planner" {
  name               = "${local.name_prefix}-planner"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

locals {
  inference_profile_arn = "arn:${local.partition}:bedrock:${var.dr_region}:${local.account_id}:inference-profile/${var.bedrock_model_id}"
  foundation_model_arns = [for r in var.bedrock_destination_regions : "arn:${local.partition}:bedrock:${r}::foundation-model/${var.bedrock_foundation_model_id}"]
}

data "aws_iam_policy_document" "planner" {
  statement {
    sid       = "Logs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.planner.arn}:*"]
  }

  statement {
    sid       = "History"
    actions   = ["dynamodb:PutItem", "dynamodb:Query"]
    resources = [aws_dynamodb_table.plans.arn]
  }

  statement {
    sid       = "ModelThroughTheProfile"
    actions   = ["bedrock:InvokeModel"]
    resources = [local.inference_profile_arn]
  }

  # The profile routes to the foundation model in its destination Regions; the condition keeps the grant
  # usable only through this profile.
  statement {
    sid       = "ModelBehindTheProfile"
    actions   = ["bedrock:InvokeModel"]
    resources = local.foundation_model_arns
    condition {
      test     = "StringEquals"
      variable = "bedrock:InferenceProfileArn"
      values   = [local.inference_profile_arn]
    }
  }

  dynamic "statement" {
    for_each = var.enable_guardrail ? [1] : []
    content {
      sid       = "LandingZoneGuardrail"
      actions   = ["bedrock:ApplyGuardrail"]
      resources = [local.guardrail_arn]
    }
  }

  dynamic "statement" {
    for_each = local.use_cmk ? [1] : []
    content {
      sid       = "DataKey"
      actions   = ["kms:Decrypt", "kms:GenerateDataKey", "kms:DescribeKey"]
      resources = [local.data_kms_arn]
    }
  }
}

resource "aws_iam_role_policy" "planner" {
  name   = "planner"
  role   = aws_iam_role.planner.id
  policy = data.aws_iam_policy_document.planner.json
}

resource "aws_lambda_function" "planner" {
  function_name = "${local.name_prefix}-planner"
  role          = aws_iam_role.planner.arn
  runtime       = "python3.13"
  handler       = "lambda_function.lambda_handler"
  architectures = [var.lambda_architecture]
  memory_size   = var.lambda_memory_mb
  timeout       = var.lambda_timeout_seconds

  filename         = data.archive_file.planner.output_path
  source_code_hash = data.archive_file.planner.output_base64sha256

  reserved_concurrent_executions = var.lambda_reserved_concurrency
  kms_key_arn                    = local.data_kms_arn

  tracing_config {
    mode = "Active"
  }

  logging_config {
    log_format = "JSON"
    log_group  = aws_cloudwatch_log_group.planner.name
  }

  environment {
    variables = merge(
      {
        TABLE_NAME       = aws_dynamodb_table.plans.name
        HISTORY_LIMIT    = tostring(var.history_limit)
        RETENTION_DAYS   = tostring(var.retention_days)
        BEDROCK_MODEL_ID = var.bedrock_model_id
        BEDROCK_REGION   = var.dr_region
        ALB_ARN          = module.alb.arn
        ALB_REGION       = var.primary_region
        MAX_TASKS_CHARS  = tostring(var.max_tasks_chars)
        DAILY_PLAN_LIMIT = tostring(var.daily_plan_limit)
      },
      var.enable_guardrail ? {
        GUARDRAIL_ID      = local.guardrail_id
        GUARDRAIL_VERSION = local.guardrail_version
        GUARDRAIL_REGION  = var.primary_region
      } : {},
      var.alb_key_url_template != "" ? { ALB_KEY_URL_TEMPLATE = var.alb_key_url_template } : {},
      { AUTH_MODE = "alb" },
    )
  }

  depends_on = [aws_iam_role_policy.planner, terraform_data.landing_zone_contract]
}

# Second copy for API Gateway only (AUTH_MODE=jwt). The web task may invoke only the alb function, and API
# Gateway only this one, so neither path can be used to forge the other.
resource "aws_lambda_function" "planner_api" {
  count = var.enable_http_api ? 1 : 0

  function_name = "${local.name_prefix}-planner-api"
  role          = aws_iam_role.planner.arn
  runtime       = "python3.13"
  handler       = "lambda_function.lambda_handler"
  architectures = [var.lambda_architecture]
  memory_size   = var.lambda_memory_mb
  timeout       = var.lambda_timeout_seconds

  filename         = data.archive_file.planner.output_path
  source_code_hash = data.archive_file.planner.output_base64sha256

  reserved_concurrent_executions = var.lambda_reserved_concurrency
  kms_key_arn                    = local.data_kms_arn

  tracing_config {
    mode = "Active"
  }

  logging_config {
    log_format = "JSON"
    log_group  = aws_cloudwatch_log_group.planner.name
  }

  environment {
    variables = merge(
      {
        TABLE_NAME       = aws_dynamodb_table.plans.name
        HISTORY_LIMIT    = tostring(var.history_limit)
        RETENTION_DAYS   = tostring(var.retention_days)
        BEDROCK_MODEL_ID = var.bedrock_model_id
        BEDROCK_REGION   = var.dr_region
        MAX_TASKS_CHARS  = tostring(var.max_tasks_chars)
        DAILY_PLAN_LIMIT = tostring(var.daily_plan_limit)
      },
      var.enable_guardrail ? {
        GUARDRAIL_ID      = local.guardrail_id
        GUARDRAIL_VERSION = local.guardrail_version
        GUARDRAIL_REGION  = var.primary_region
      } : {},
      { AUTH_MODE = "jwt" },
    )
  }

  depends_on = [aws_iam_role_policy.planner, terraform_data.landing_zone_contract]
}

resource "aws_cloudwatch_metric_alarm" "planner_errors" {
  count = var.enable_alarms ? 1 : 0

  alarm_name          = "${local.name_prefix}-planner-errors"
  alarm_description   = "The planner function is failing"
  namespace           = "AWS/Lambda"
  metric_name         = "Errors"
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 3
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.monitoring_topic_arn != null ? [local.monitoring_topic_arn] : []
  ok_actions          = local.monitoring_topic_arn != null ? [local.monitoring_topic_arn] : []

  dimensions = {
    FunctionName = aws_lambda_function.planner.function_name
  }
}
