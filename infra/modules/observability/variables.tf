variable "name_prefix" {
  type        = string
  description = "Name prefix applied to observability resources."
}

variable "otel_exporter_otlp_endpoint" {
  type        = string
  description = "OTLP exporter endpoint forwarded to compute tasks."
}

variable "log_retention_days" {
  type        = number
  description = "CloudWatch log retention in days."
  default     = 14
}
