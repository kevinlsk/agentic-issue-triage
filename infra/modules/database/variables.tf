variable "name_prefix" {
  type        = string
  description = "Name prefix applied to database resources."
}

variable "vpc_id" {
  type        = string
  description = "VPC identifier that hosts the RDS security group."
}

variable "private_subnet_ids" {
  type        = list(string)
  description = "Private subnet identifiers used by the RDS subnet group."
}

variable "api_security_group_id" {
  type        = string
  description = "API task security group allowed to reach PostgreSQL."
}

variable "worker_security_group_id" {
  type        = string
  description = "Worker task security group allowed to reach PostgreSQL."
}

variable "demo_mode" {
  type        = bool
  description = "When true, RDS deletion protection is disabled and the final snapshot is skipped."
  default     = false
}

variable "engine_version" {
  type        = string
  description = "PostgreSQL engine version. Must be a 16.x release that supports pgvector."
  default     = "16.6"

  validation {
    condition     = startswith(var.engine_version, "16")
    error_message = "engine_version must start with 16."
  }
}

variable "instance_class" {
  type        = string
  description = "RDS instance class."
  default     = "db.t4g.micro"
}

variable "allocated_storage" {
  type        = number
  description = "Allocated RDS storage in gibibytes."
  default     = 20
}

variable "backup_retention_period" {
  type        = number
  description = "RDS backup retention in days."
  default     = 7

  validation {
    condition     = var.backup_retention_period >= 7
    error_message = "backup_retention_period must be at least 7."
  }
}

variable "database_name" {
  type        = string
  description = "Initial PostgreSQL database name."
  default     = "triage"
}

variable "database_username" {
  type        = string
  description = "Master username for the RDS instance."
  default     = "triage"
}
