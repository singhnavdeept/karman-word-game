variable "aws_region" {
  type    = string
  default = "us-east-1"
}

variable "project_name" {
  type    = string
  default = "karman"
}

variable "db_password" {
  type      = string
  sensitive = true
}

variable "admin_api_key" {
  type      = string
  sensitive = true
}

variable "device_signing_secret" {
  type      = string
  sensitive = true
}

variable "cors_origins" {
  type    = string
  default = "*"
}

variable "image_tag" {
  type    = string
  default = "latest"
}

variable "acm_certificate_arn" {
  type        = string
  default     = ""
  description = "Optional ACM certificate ARN to enable HTTPS (443) on the ALB."
}

variable "validation_llm_endpoint" {
  type    = string
  default = ""
}

variable "validation_llm_api_key" {
  type      = string
  sensitive = true
  default   = ""
}
