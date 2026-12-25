mock_provider "aws" {
  override_during = plan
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

run "ecs_fargate_runs_api_and_worker" {
  command = plan

  assert {
    condition     = aws_ecs_cluster.this.name != ""
    error_message = "compute module must create an ECS cluster"
  }

  assert {
    condition     = aws_lb_target_group.api.health_check[0].path == "/health/live"
    error_message = "API target group health check path must be /health/live"
  }

  assert {
    condition     = aws_ecs_service.api.launch_type == "FARGATE"
    error_message = "API must run as a Fargate service"
  }

  assert {
    condition     = aws_ecs_task_definition.api.family == "${var.name_prefix}-api"
    error_message = "API service must run the API task definition"
  }

  assert {
    condition     = can(regex("aws_ecs_task_definition\\.api\\.arn", file("${path.module}/main.tf")))
    error_message = "API service must reference the API task definition"
  }

  assert {
    condition     = aws_ecs_service.worker.launch_type == "FARGATE"
    error_message = "worker must run as a Fargate service"
  }

  assert {
    condition     = jsondecode(aws_ecs_task_definition.worker.container_definitions)[0].command == ["python", "-m", "issue_triage", "worker"]
    error_message = "worker task definition must run python -m issue_triage worker"
  }

  assert {
    condition     = aws_ecs_service.api.network_configuration[0].assign_public_ip == false
    error_message = "API tasks must not be assigned public IPs"
  }

  assert {
    condition     = aws_ecs_service.worker.network_configuration[0].assign_public_ip == false
    error_message = "worker tasks must not be assigned public IPs"
  }

  assert {
    condition     = !can(regex("(?i)sqs|queue_url|QUEUE_URL", aws_ecs_task_definition.api.container_definitions))
    error_message = "API task definition must not reference an SQS queue URL"
  }

  assert {
    condition     = !can(regex("(?i)sqs|queue_url|QUEUE_URL", aws_ecs_task_definition.worker.container_definitions))
    error_message = "worker task definition must not reference an SQS queue URL"
  }
}

run "bedrock_iam_is_scoped_to_configured_model_arns" {
  command = plan

  assert {
    condition = alltrue([
      for statement in jsondecode(aws_iam_role_policy.task.policy).Statement :
      !(
        anytrue([for action in flatten([statement.Action]) : startswith(action, "bedrock:")]) &&
        contains(flatten([statement.Resource]), "*")
      )
    ])
    error_message = "no bedrock statement may use Resource=*"
  }

  assert {
    condition = length([
      for statement in jsondecode(aws_iam_role_policy.task.policy).Statement :
      statement if contains(flatten([statement.Action]), "bedrock:InvokeModel")
    ]) == 1
    error_message = "task policy must include bedrock:InvokeModel"
  }

  assert {
    condition = toset(flatten([
      for statement in jsondecode(aws_iam_role_policy.task.policy).Statement :
      statement.Resource if contains(flatten([statement.Action]), "bedrock:InvokeModel")
    ])) == toset([var.bedrock_embedding_model_arn, var.bedrock_triage_model_arn])
    error_message = "bedrock:InvokeModel Resource must be exactly the configured model ARNs"
  }

  assert {
    condition = alltrue([
      for statement in jsondecode(aws_iam_role_policy.task.policy).Statement :
      !contains(flatten([statement.Action]), "*") && !contains(flatten([statement.Resource]), "*")
    ])
    error_message = "task policy must not include Action=* or Resource=*"
  }
}

run "ecs_tasks_read_database_secret_by_arn" {
  command = plan

  assert {
    condition     = can(regex(var.database_secret_arn, aws_ecs_task_definition.api.container_definitions))
    error_message = "API task definition must reference the database secret ARN via valueFrom"
  }

  assert {
    condition     = can(regex(var.database_secret_arn, aws_ecs_task_definition.worker.container_definitions))
    error_message = "worker task definition must reference the database secret ARN via valueFrom"
  }

  assert {
    condition     = can(regex("valueFrom", aws_ecs_task_definition.api.container_definitions))
    error_message = "API task definition must use a secrets valueFrom block"
  }
}

run "compute_logs_and_otlp_are_wired" {
  command = plan

  assert {
    condition = alltrue([
      for statement in jsondecode(aws_iam_role_policy.task.policy).Statement :
      !(
        anytrue([for action in flatten([statement.Action]) : startswith(action, "logs:")]) &&
        contains(flatten([statement.Resource]), "*")
      )
    ])
    error_message = "log-write actions must not use Resource=*"
  }

  assert {
    condition = alltrue([
      for statement in jsondecode(aws_iam_role_policy.task.policy).Statement :
      !anytrue([for action in flatten([statement.Action]) : startswith(action, "logs:")]) ||
      alltrue([
        for resource in flatten([statement.Resource]) :
        startswith(resource, var.api_log_group_arn) || startswith(resource, var.worker_log_group_arn)
      ])
    ])
    error_message = "compute must be granted log-write actions only on the API and worker log group ARNs"
  }

  assert {
    condition     = can(regex("OTEL_EXPORTER_OTLP_ENDPOINT", aws_ecs_task_definition.api.container_definitions))
    error_message = "API task environment must include OTEL_EXPORTER_OTLP_ENDPOINT"
  }

  assert {
    condition     = can(regex(var.otel_exporter_otlp_endpoint, aws_ecs_task_definition.api.container_definitions))
    error_message = "API task environment must plumb the OTLP endpoint variable"
  }

  assert {
    condition     = can(regex("OTEL_EXPORTER_OTLP_ENDPOINT", aws_ecs_task_definition.worker.container_definitions))
    error_message = "worker task environment must include OTEL_EXPORTER_OTLP_ENDPOINT"
  }
}

run "rejects_wildcard_bedrock_arns" {
  command = plan

  variables {
    bedrock_embedding_model_arn = "*"
  }

  expect_failures = [
    var.bedrock_embedding_model_arn,
  ]
}
