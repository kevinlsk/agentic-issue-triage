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

run "root_declares_required_variables_and_four_modules" {
  command = plan

  assert {
    condition     = can(var.demo_mode)
    error_message = "root must declare demo_mode"
  }

  assert {
    condition     = var.demo_mode == false
    error_message = "demo_mode must default to false"
  }

  assert {
    condition     = can(var.bedrock_embedding_model_arn) && can(var.bedrock_triage_model_arn)
    error_message = "root must declare Bedrock model ARN variables"
  }

  assert {
    condition     = can(var.otel_exporter_otlp_endpoint)
    error_message = "root must declare otel_exporter_otlp_endpoint"
  }

  assert {
    condition     = can(regex("module\\s+\"network\"", file("${path.module}/main.tf")))
    error_message = "root must instantiate module network"
  }

  assert {
    condition     = can(regex("module\\s+\"database\"", file("${path.module}/main.tf")))
    error_message = "root must instantiate module database"
  }

  assert {
    condition     = can(regex("module\\s+\"compute\"", file("${path.module}/main.tf")))
    error_message = "root must instantiate module compute"
  }

  assert {
    condition     = can(regex("module\\s+\"observability\"", file("${path.module}/main.tf")))
    error_message = "root must instantiate module observability"
  }

  assert {
    condition     = !can(regex("module\\s+\"queue\"", file("${path.module}/main.tf")))
    error_message = "root must not instantiate a queue module"
  }
}

run "stack_has_no_sqs_or_s3_resources" {
  command = plan

  assert {
    condition = alltrue([
      for tf_file in [
        "main.tf",
        "outputs.tf",
        "providers.tf",
        "variables.tf",
        "versions.tf",
        "modules/network/main.tf",
        "modules/network/outputs.tf",
        "modules/network/variables.tf",
        "modules/network/versions.tf",
        "modules/database/main.tf",
        "modules/database/outputs.tf",
        "modules/database/variables.tf",
        "modules/database/versions.tf",
        "modules/compute/iam.tf",
        "modules/compute/main.tf",
        "modules/compute/outputs.tf",
        "modules/compute/variables.tf",
        "modules/compute/versions.tf",
        "modules/observability/main.tf",
        "modules/observability/outputs.tf",
        "modules/observability/variables.tf",
        "modules/observability/versions.tf",
      ] :
      !can(regex("resource\\s+\"aws_sqs_queue\"", file("${path.module}/${tf_file}"))) &&
      !can(regex("resource\\s+\"aws_s3_bucket\"", file("${path.module}/${tf_file}"))) &&
      !can(regex("module\\s+\"queue\"", file("${path.module}/${tf_file}")))
    ])
    error_message = "stack must not declare aws_sqs_queue, aws_s3_bucket, or a queue module"
  }
}

run "database_and_compute_consume_network_outputs" {
  command = plan

  assert {
    condition     = can(regex("module\\.network\\.vpc_id", file("${path.module}/main.tf")))
    error_message = "database and compute must take vpc_id from network outputs"
  }

  assert {
    condition     = can(regex("module\\.network\\.private_subnet_ids", file("${path.module}/main.tf")))
    error_message = "database and compute must take private subnet ids from network outputs"
  }

  assert {
    condition     = !can(regex("cidr_block\\s*=", file("${path.module}/modules/database/main.tf")))
    error_message = "database module must not hard-code cidrs"
  }

  assert {
    condition     = !can(regex("cidr_block\\s*=", file("${path.module}/modules/compute/main.tf")))
    error_message = "compute module must not hard-code cidrs"
  }
}

run "root_outputs_exclude_secrets_and_queue_url" {
  command = plan

  assert {
    condition     = output.cluster_name == "${var.name_prefix}-cluster" && output.service_name == "${var.name_prefix}-api"
    error_message = "root outputs must include cluster_name and service_name"
  }

  assert {
    condition     = can(regex("output\\s+\"vpc_id\"", file("${path.module}/outputs.tf")))
    error_message = "root must declare output vpc_id"
  }

  assert {
    condition     = can(regex("output\\s+\"rds_endpoint\"", file("${path.module}/outputs.tf")))
    error_message = "root must declare output rds_endpoint"
  }

  assert {
    condition     = can(regex("output\\s+\"cluster_name\"", file("${path.module}/outputs.tf")))
    error_message = "root must declare output cluster_name"
  }

  assert {
    condition     = can(regex("output\\s+\"service_name\"", file("${path.module}/outputs.tf")))
    error_message = "root must declare output service_name"
  }

  assert {
    condition     = !can(regex("output\\s+\"queue_url\"", file("${path.module}/outputs.tf")))
    error_message = "root must not export queue_url"
  }

  assert {
    condition = alltrue([
      for tf_file in fileset(path.module, "*.tf") :
      !can(regex("output\\s+\"[^\"]*(password|secret_value|access_key|queue_url|database_url)[^\"]*\"", file("${path.module}/${tf_file}")))
    ])
    error_message = "root output names must not expose passwords, secret values, access keys, database URLs, or queue_url"
  }
}

run "non_default_region_derives_availability_zones" {
  command = plan

  variables {
    aws_region = "eu-west-2"
  }

  assert {
    condition     = module.network.private_subnet_availability_zones == ["eu-west-2a", "eu-west-2b"]
    error_message = "aws_region=eu-west-2 must place private subnets in eu-west-2a and eu-west-2b"
  }

  assert {
    condition     = module.network.public_subnet_availability_zones == ["eu-west-2a", "eu-west-2b"]
    error_message = "aws_region=eu-west-2 must place public subnets in eu-west-2a and eu-west-2b"
  }
}

run "demo_mode_false_protects_rds" {
  command = plan

  variables {
    demo_mode = false
  }

  assert {
    condition     = module.database.deletion_protection == true
    error_message = "demo_mode=false must plan RDS deletion_protection=true"
  }

  assert {
    condition     = module.database.skip_final_snapshot == false
    error_message = "demo_mode=false must plan RDS skip_final_snapshot=false"
  }

  assert {
    condition     = module.database.secret_recovery_window_in_days == 30
    error_message = "demo_mode=false must plan Secrets Manager recovery_window_in_days=30"
  }
}

run "demo_mode_true_allows_rds_teardown" {
  command = plan

  variables {
    demo_mode = true
  }

  assert {
    condition     = module.database.deletion_protection == false
    error_message = "demo_mode=true must plan RDS deletion_protection=false"
  }

  assert {
    condition     = module.database.skip_final_snapshot == true
    error_message = "demo_mode=true must plan RDS skip_final_snapshot=true"
  }

  assert {
    condition     = module.database.secret_recovery_window_in_days == 0
    error_message = "demo_mode=true must plan Secrets Manager recovery_window_in_days=0"
  }
}

run "rejects_wildcard_bedrock_embedding_arn" {
  command = plan

  variables {
    bedrock_embedding_model_arn = "*"
  }

  expect_failures = [
    var.bedrock_embedding_model_arn,
  ]
}

run "rejects_wildcard_bedrock_triage_arn" {
  command = plan

  variables {
    bedrock_triage_model_arn = "*"
  }

  expect_failures = [
    var.bedrock_triage_model_arn,
  ]
}
