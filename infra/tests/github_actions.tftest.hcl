mock_provider "aws" {
  override_during = plan
}

variables {
  aws_region                  = "us-east-1"
  name_prefix                 = "issue-triage"
  bedrock_embedding_model_arn = "arn:aws:bedrock:us-east-1::foundation-model/amazon.titan-embed-text-v2:0"
  bedrock_triage_model_arn    = "arn:aws:bedrock:us-east-1::foundation-model/anthropic.claude-3-haiku-20240307-v1:0"
  otel_exporter_otlp_endpoint = "http://otel-collector.internal:4317"
  container_image             = "public.ecr.aws/docker/library/python:3.12-slim"
}

run "github_actions_can_run_terraform_test_offline" {
  command = plan

  assert {
    condition     = fileexists("${path.module}/../.github/workflows/terraform.yml")
    error_message = ".github/workflows/terraform.yml must exist"
  }

  assert {
    condition     = can(regex("terraform fmt -check", file("${path.module}/../.github/workflows/terraform.yml")))
    error_message = "workflow must run terraform fmt -check"
  }

  assert {
    condition     = can(regex("terraform validate", file("${path.module}/../.github/workflows/terraform.yml")))
    error_message = "workflow must run terraform validate"
  }

  assert {
    condition     = can(regex("terraform test", file("${path.module}/../.github/workflows/terraform.yml")))
    error_message = "workflow must run terraform test"
  }

  assert {
    condition     = !can(regex("terraform apply", file("${path.module}/../.github/workflows/terraform.yml")))
    error_message = "workflow must not terraform apply"
  }

  assert {
    condition     = !can(regex("AWS_ACCESS_KEY_ID|AWS_SECRET_ACCESS_KEY|aws-actions/configure-aws-credentials", file("${path.module}/../.github/workflows/terraform.yml")))
    error_message = "workflow must run terraform test with no AWS credentials"
  }

  assert {
    condition     = !fileexists("${path.module}/../.github/workflows/ci.yml")
    error_message = "M16 must not add or modify .github/workflows/ci.yml"
  }
}
