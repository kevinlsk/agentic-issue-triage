mock_provider "aws" {
  override_during = plan
}

variables {
  aws_region                  = "us-east-1"
  name_prefix                 = "issue-triage"
  demo_mode                   = true
  bedrock_embedding_model_arn = "arn:aws:bedrock:us-east-1::foundation-model/amazon.titan-embed-text-v2:0"
  bedrock_triage_model_arn    = "arn:aws:bedrock:us-east-1::foundation-model/anthropic.claude-3-haiku-20240307-v1:0"
  otel_exporter_otlp_endpoint = "http://otel-collector.internal:4317"
  container_image             = "public.ecr.aws/docker/library/python:3.12-slim"
}

run "up_script_applies_the_stack_with_local_demo_state" {
  command = plan

  assert {
    condition     = fileexists("${path.module}/../scripts/tf-up.sh")
    error_message = "scripts/tf-up.sh must exist"
  }

  assert {
    condition     = can(regex("terraform init", file("${path.module}/../scripts/tf-up.sh")))
    error_message = "up script must run terraform init"
  }

  assert {
    condition     = can(regex("terraform apply", file("${path.module}/../scripts/tf-up.sh")))
    error_message = "up script must run terraform apply"
  }

  assert {
    condition     = can(regex("terraform plan", file("${path.module}/../scripts/tf-up.sh")))
    error_message = "up script must expose a terraform plan dry-run path"
  }

  assert {
    condition     = can(regex("demo_mode=true", file("${path.module}/../scripts/tf-up.sh")))
    error_message = "up script must pass demo_mode=true"
  }

  assert {
    condition     = !can(regex("backend-config", file("${path.module}/../scripts/tf-up.sh")))
    error_message = "up script must not require a remote backend for demo mode"
  }

  assert {
    condition     = !can(regex("backend\\s+\"", file("${path.module}/versions.tf"))) && !can(regex("backend\\s+\"", file("${path.module}/providers.tf")))
    error_message = "demo mode must use local state with no remote backend block"
  }

  assert {
    condition     = can(regex("scripts/tf-up\\.sh", file("${path.module}/README.md")))
    error_message = "infra/README.md must document scripts/tf-up.sh"
  }

  assert {
    condition     = module.database.deletion_protection == false
    error_message = "demo_mode=true plan must set RDS deletion_protection=false"
  }

  assert {
    condition     = module.database.skip_final_snapshot == true
    error_message = "demo_mode=true plan must set RDS skip_final_snapshot=true"
  }
}
