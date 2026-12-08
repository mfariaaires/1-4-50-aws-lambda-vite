variable "aws_region" {
  description = "AWS region where all resources are created."
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Prefix used to name the Lambda function, IAM role and HTTP API."
  type        = string
  default     = "todo-serverless"

  validation {
    condition     = can(regex("^[a-z0-9-]{3,40}$", var.project_name))
    error_message = "project_name must be 3-40 characters: lowercase letters, digits or hyphens."
  }
}

variable "environment" {
  description = "Deployment environment tag (dev, staging, prod)."
  type        = string
  default     = "dev"
}

variable "table_name" {
  description = "DynamoDB table name (must match TABLE_NAME used by the backend)."
  type        = string
  default     = "todo-tasks"
}

variable "cors_allow_origin" {
  description = "Allowed CORS origin, e.g. https://my-app.vercel.app. Use * only for testing."
  type        = string
  default     = "*"
}

variable "lambda_memory_size" {
  description = "Lambda memory in MB (CPU scales with memory)."
  type        = number
  default     = 256

  validation {
    condition     = var.lambda_memory_size >= 128 && var.lambda_memory_size <= 10240
    error_message = "lambda_memory_size must be between 128 and 10240 MB."
  }
}

variable "lambda_timeout" {
  description = "Lambda timeout in seconds (API Gateway HTTP API caps integrations at 30 s)."
  type        = number
  default     = 10

  validation {
    condition     = var.lambda_timeout >= 1 && var.lambda_timeout <= 29
    error_message = "lambda_timeout must be between 1 and 29 seconds."
  }
}

variable "log_retention_days" {
  description = "CloudWatch Logs retention for the Lambda log group."
  type        = number
  default     = 14
}

variable "throttling_rate_limit" {
  description = "Steady-state requests per second allowed by the API stage."
  type        = number
  default     = 20
}

variable "throttling_burst_limit" {
  description = "Burst requests allowed by the API stage."
  type        = number
  default     = 50
}
