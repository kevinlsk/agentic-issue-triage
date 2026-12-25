output "api_log_group_name" {
  value       = aws_cloudwatch_log_group.api.name
  description = "CloudWatch log group name for the API service."
}

output "worker_log_group_name" {
  value       = aws_cloudwatch_log_group.worker.name
  description = "CloudWatch log group name for the worker service."
}

output "api_log_group_arn" {
  value       = aws_cloudwatch_log_group.api.arn
  description = "CloudWatch log group ARN for the API service."
}

output "worker_log_group_arn" {
  value       = aws_cloudwatch_log_group.worker.arn
  description = "CloudWatch log group ARN for the worker service."
}

output "otel_exporter_otlp_endpoint" {
  value       = var.otel_exporter_otlp_endpoint
  description = "OTLP exporter endpoint forwarded to compute tasks."
}
