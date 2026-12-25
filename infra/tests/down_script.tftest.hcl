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

run "down_script_destroys_without_rds_snapshot_or_deletion_protection_traps" {
  command = plan

  assert {
    condition     = module.database.deletion_protection == false
    error_message = "demo destroy plan must set RDS deletion_protection=false"
  }

  assert {
    condition     = module.database.skip_final_snapshot == true
    error_message = "demo destroy plan must set RDS skip_final_snapshot=true"
  }

  assert {
    condition     = fileexists("${path.module}/../scripts/tf-down.sh")
    error_message = "scripts/tf-down.sh must exist"
  }

  assert {
    condition     = can(regex("terraform destroy -auto-approve", file("${path.module}/../scripts/tf-down.sh")))
    error_message = "down script must run terraform destroy -auto-approve"
  }

  assert {
    condition     = !can(regex("-target=", file("${path.module}/../scripts/tf-down.sh")))
    error_message = "down script must not skip destroy of log groups or NAT/EIP resources"
  }

  assert {
    condition     = can(regex("aws_cloudwatch_log_group", file("${path.module}/modules/observability/main.tf")))
    error_message = "log groups must remain in the destroy graph"
  }

  assert {
    condition     = can(regex("resource\\s+\"aws_nat_gateway\"", file("${path.module}/modules/network/main.tf")))
    error_message = "NAT gateway must remain in the destroy graph"
  }

  assert {
    condition     = can(regex("resource\\s+\"aws_eip\"", file("${path.module}/modules/network/main.tf")))
    error_message = "NAT EIP must remain in the destroy graph"
  }

  assert {
    condition = alltrue([
      for tf_file in [
        "main.tf",
        "modules/network/main.tf",
        "modules/database/main.tf",
        "modules/compute/main.tf",
        "modules/observability/main.tf",
      ] :
      !can(regex("resource\\s+\"aws_s3_bucket\"", file("${path.module}/${tf_file}"))) &&
      !can(regex("force_destroy", file("${path.module}/${tf_file}")))
    ])
    error_message = "stack must not require S3 force_destroy"
  }

  assert {
    condition     = can(regex("scripts/tf-down\\.sh", file("${path.module}/README.md")))
    error_message = "infra/README.md must document scripts/tf-down.sh"
  }
}
