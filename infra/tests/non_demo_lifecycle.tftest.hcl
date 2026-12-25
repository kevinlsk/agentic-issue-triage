mock_provider "aws" {
  override_during = plan
}

variables {
  aws_region                  = "us-east-1"
  name_prefix                 = "issue-triage"
  demo_mode                   = false
  bedrock_embedding_model_arn = "arn:aws:bedrock:us-east-1::foundation-model/amazon.titan-embed-text-v2:0"
  bedrock_triage_model_arn    = "arn:aws:bedrock:us-east-1::foundation-model/anthropic.claude-3-haiku-20240307-v1:0"
  otel_exporter_otlp_endpoint = "http://otel-collector.internal:4317"
  container_image             = "public.ecr.aws/docker/library/python:3.12-slim"
}

run "non_demo_mode_does_not_silently_disable_deletion_protection" {
  command = plan

  assert {
    condition     = module.database.deletion_protection == true
    error_message = "demo_mode=false must keep RDS deletion_protection=true"
  }

  assert {
    condition     = module.database.skip_final_snapshot == false
    error_message = "demo_mode=false must keep RDS skip_final_snapshot=false"
  }

  assert {
    condition     = fileexists("${path.module}/../scripts/tf-down.sh")
    error_message = "scripts/tf-down.sh must exist"
  }

  assert {
    condition     = can(regex("CONFIRM_DESTROY", file("${path.module}/../scripts/tf-down.sh")))
    error_message = "down script must refuse non-demo destroy without CONFIRM_DESTROY"
  }

  assert {
    condition     = can(regex("CONFIRM_DESTROY", file("${path.module}/README.md")))
    error_message = "infra/README.md must document CONFIRM_DESTROY for non-demo teardown"
  }
}
