variable "name_prefix" {
  type        = string
  description = "Name prefix applied to compute resources."
}

variable "aws_region" {
  type        = string
  description = "AWS region used by task logging and Bedrock calls."
}

variable "vpc_id" {
  type        = string
  description = "VPC identifier that hosts the load balancer and ECS services."
}

variable "private_subnet_ids" {
  type        = list(string)
  description = "Private subnet identifiers for API and worker tasks."
}

variable "public_subnet_ids" {
  type        = list(string)
  description = "Public subnet identifiers for the API load balancer."
}

variable "api_security_group_id" {
  type        = string
  description = "Security group identifier attached to API tasks."
}

variable "worker_security_group_id" {
  type        = string
  description = "Security group identifier attached to worker tasks."
}

variable "alb_security_group_id" {
  type        = string
  description = "Security group identifier attached to the API load balancer."
}

variable "database_secret_arn" {
  type        = string
  description = "Secrets Manager ARN injected into task definitions as DATABASE_URL."
}

variable "api_log_group_name" {
  type        = string
  description = "CloudWatch log group name for API tasks."
}

variable "worker_log_group_name" {
  type        = string
  description = "CloudWatch log group name for worker tasks."
}

variable "api_log_group_arn" {
  type        = string
  description = "CloudWatch log group ARN for API tasks."
}

variable "worker_log_group_arn" {
  type        = string
  description = "CloudWatch log group ARN for worker tasks."
}

variable "bedrock_embedding_model_arn" {
  type        = string
  description = "Bedrock embedding model ARN granted to the task role."

  validation {
    condition     = can(regex("^arn:aws:bedrock:[a-z0-9-]+:[0-9]*:(foundation-model|inference-profile|provisioned-model)/[A-Za-z0-9._:-]+$", var.bedrock_embedding_model_arn)) && !strcontains(var.bedrock_embedding_model_arn, "*")
    error_message = "bedrock_embedding_model_arn must be a specific Bedrock model ARN without wildcards."
  }
}

variable "bedrock_triage_model_arn" {
  type        = string
  description = "Bedrock triage model ARN granted to the task role."

  validation {
    condition     = can(regex("^arn:aws:bedrock:[a-z0-9-]+:[0-9]*:(foundation-model|inference-profile|provisioned-model)/[A-Za-z0-9._:-]+$", var.bedrock_triage_model_arn)) && !strcontains(var.bedrock_triage_model_arn, "*")
    error_message = "bedrock_triage_model_arn must be a specific Bedrock model ARN without wildcards."
  }
}

variable "otel_exporter_otlp_endpoint" {
  type        = string
  description = "OTLP exporter endpoint injected into API and worker task environments."
}

variable "container_image" {
  type        = string
  description = "Container image used by the API and worker tasks."
}

variable "api_cpu" {
  type        = number
  description = "Fargate CPU units for the API task."
  default     = 256
}

variable "api_memory" {
  type        = number
  description = "Fargate memory in MiB for the API task."
  default     = 512
}

variable "worker_cpu" {
  type        = number
  description = "Fargate CPU units for the worker task."
  default     = 256
}

variable "worker_memory" {
  type        = number
  description = "Fargate memory in MiB for the worker task."
  default     = 512
}

variable "desired_count" {
  type        = number
  description = "Desired task count for the API and worker services."
  default     = 1
}
