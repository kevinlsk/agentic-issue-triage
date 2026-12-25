variable "aws_region" {
  type        = string
  description = "AWS region for the triage stack."
  default     = "us-east-1"
}

variable "availability_zones" {
  type        = list(string)
  description = "Optional availability zones for public and private subnets. Defaults to the first two zones in aws_region."
  default     = null
}

variable "name_prefix" {
  type        = string
  description = "Name prefix applied to stack resources."
  default     = "issue-triage"
}

variable "demo_mode" {
  type        = bool
  description = "When true, RDS deletion protection is disabled and the final snapshot is skipped."
  default     = false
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
  default     = "public.ecr.aws/docker/library/python:3.12-slim"
}
