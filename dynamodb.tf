# ---------------------------------------------------------------- plan history
# One partition per user: a user can only ever query their own plans. Items expire through TTL.
resource "aws_dynamodb_table" "plans" {
  name         = "${local.name_prefix}-plans"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "userId"
  range_key    = "sk"

  attribute {
    name = "userId"
    type = "S"
  }

  attribute {
    name = "sk"
    type = "S"
  }

  ttl {
    attribute_name = "expiresAt"
    enabled        = true
  }

  point_in_time_recovery {
    enabled = var.enable_pitr
  }

  server_side_encryption {
    enabled     = true
    kms_key_arn = local.data_kms_arn
  }

  deletion_protection_enabled = var.table_deletion_protection

  depends_on = [terraform_data.landing_zone_contract]
}
