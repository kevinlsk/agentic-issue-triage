mock_provider "aws" {
  override_during = plan
}

variables {
  name_prefix                 = "issue-triage"
  otel_exporter_otlp_endpoint = "http://otel-collector.internal:4317"
}

run "observability_creates_api_and_worker_log_groups" {
  command = plan

  assert {
    condition     = aws_cloudwatch_log_group.api.name != ""
    error_message = "observability module must create an API CloudWatch log group"
  }

  assert {
    condition     = aws_cloudwatch_log_group.worker.name != ""
    error_message = "observability module must create a worker CloudWatch log group"
  }

  assert {
    condition     = can(regex("output\\s+\"api_log_group_arn\"", file("${path.module}/outputs.tf")))
    error_message = "observability must export the API log group ARN"
  }

  assert {
    condition     = can(regex("output\\s+\"worker_log_group_arn\"", file("${path.module}/outputs.tf")))
    error_message = "observability must export the worker log group ARN"
  }

  assert {
    condition     = output.otel_exporter_otlp_endpoint == var.otel_exporter_otlp_endpoint
    error_message = "observability must plumb the OTLP endpoint without embedding credentials"
  }

  assert {
    condition     = !can(regex("(?i)(password|secret|token|access_key)", output.otel_exporter_otlp_endpoint))
    error_message = "OTLP endpoint output must not embed credentials"
  }
}
