variable "name_prefix" {
  type = string
}

variable "region" {
  type = string
}

variable "cluster_name" {
  type = string
}

variable "alb_arn_suffix" {
  type = string
}

variable "services" {
  type = map(object({
    name          = string
    tg_arn_suffix = string
  }))
}

variable "lambda_function_name" {
  type = string
}

variable "table_name" {
  type = string
}
