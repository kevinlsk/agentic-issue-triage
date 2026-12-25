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

run "bedrock_invokemodel_resources_are_never_wildcard_and_wildcard_arns_fail_validation" {
  command = plan

  module {
    source = "./modules/compute"
  }

  variables {
    name_prefix                 = "issue-triage"
    aws_region                  = "us-east-1"
    vpc_id                      = "vpc-0123456789abcdef0"
    private_subnet_ids          = ["subnet-private-a", "subnet-private-b"]
    public_subnet_ids           = ["subnet-public-a", "subnet-public-b"]
    api_security_group_id       = "sg-api"
    worker_security_group_id    = "sg-worker"
    alb_security_group_id       = "sg-alb"
    database_secret_arn         = "arn:aws:secretsmanager:us-east-1:123456789012:secret:issue-triage/database-url"
    api_log_group_name          = "/ecs/issue-triage/api"
    worker_log_group_name       = "/ecs/issue-triage/worker"
    api_log_group_arn           = "arn:aws:logs:us-east-1:123456789012:log-group:/ecs/issue-triage/api"
    worker_log_group_arn        = "arn:aws:logs:us-east-1:123456789012:log-group:/ecs/issue-triage/worker"
    bedrock_embedding_model_arn = "arn:aws:bedrock:us-east-1::foundation-model/amazon.titan-embed-text-v2:0"
    bedrock_triage_model_arn    = "arn:aws:bedrock:us-east-1::foundation-model/anthropic.claude-3-haiku-20240307-v1:0"
    otel_exporter_otlp_endpoint = "http://otel-collector.internal:4317"
    container_image             = "public.ecr.aws/docker/library/python:3.12-slim"
  }

  assert {
    condition = alltrue([
      for statement in jsondecode(aws_iam_role_policy.task.policy).Statement :
      !(
        contains(flatten([statement.Action]), "bedrock:InvokeModel") &&
        contains(flatten([statement.Resource]), "*")
      )
    ])
    error_message = "no statement whose Action includes bedrock:InvokeModel has Resource = \"*\""
  }

  assert {
    condition = toset(flatten([
      for statement in jsondecode(aws_iam_role_policy.task.policy).Statement :
      statement.Resource if contains(flatten([statement.Action]), "bedrock:InvokeModel")
    ])) == toset([var.bedrock_embedding_model_arn, var.bedrock_triage_model_arn])
    error_message = "default plan policy Resource list must equal the configured model ARNs"
  }

  assert {
    condition     = can(regex("resources\\s*=\\s*\\[\\s*var\\.bedrock_embedding_model_arn,\\s*var\\.bedrock_triage_model_arn,\\s*\\]", file("${path.module}/iam.tf")))
    error_message = "task aws_iam_policy_document must scope InvokeModel to the configured model ARNs"
  }
}

run "wildcard_bedrock_embedding_model_arn_fails_validation" {
  command = plan

  variables {
    bedrock_embedding_model_arn = "*"
  }

  expect_failures = [
    var.bedrock_embedding_model_arn,
  ]
}

run "wildcard_bedrock_triage_model_arn_fails_validation" {
  command = plan

  variables {
    bedrock_triage_model_arn = "*"
  }

  expect_failures = [
    var.bedrock_triage_model_arn,
  ]
}
