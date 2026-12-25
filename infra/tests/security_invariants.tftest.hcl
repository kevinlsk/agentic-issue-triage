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

run "terraform_test_with_mock_provider_aws_verifies_the_security_invariants_offline" {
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
        "modules/database/main.tf",
        "modules/compute/main.tf",
        "modules/compute/iam.tf",
        "modules/observability/main.tf",
      ] :
      !can(regex("resource\\s+\"aws_sqs_queue\"", file("${path.module}/${tf_file}"))) &&
      !can(regex("resource\\s+\"aws_s3_bucket\"", file("${path.module}/${tf_file}")))
    ])
    error_message = "stack must not declare aws_sqs_queue or aws_s3_bucket"
  }

  assert {
    condition     = can(regex("private_subnet_ids\\s*=\\s*module\\.network\\.private_subnet_ids", file("${path.module}/main.tf")))
    error_message = "RDS must use private subnet ids from the network module"
  }

  assert {
    condition     = module.database.deletion_protection == true
    error_message = "default plan must keep RDS deletion_protection enabled"
  }

  assert {
    condition     = module.database.skip_final_snapshot == false
    error_message = "default plan must keep RDS skip_final_snapshot disabled"
  }
}

run "security_invariants_rds_is_private_encrypted_and_backed_up" {
  command = plan

  module {
    source = "./modules/database"
  }

  variables {
    name_prefix              = "issue-triage"
    vpc_id                   = "vpc-0123456789abcdef0"
    private_subnet_ids       = ["subnet-private-a", "subnet-private-b"]
    api_security_group_id    = "sg-api"
    worker_security_group_id = "sg-worker"
    demo_mode                = false
  }

  assert {
    condition     = aws_db_instance.this.publicly_accessible == false
    error_message = "RDS publicly_accessible must be false"
  }

  assert {
    condition     = aws_db_instance.this.storage_encrypted == true
    error_message = "RDS storage_encrypted must be true"
  }

  assert {
    condition     = aws_db_instance.this.backup_retention_period >= 7
    error_message = "RDS backup_retention_period must be at least 7"
  }

  assert {
    condition     = aws_db_instance.this.db_subnet_group_name == aws_db_subnet_group.this.name
    error_message = "RDS must use the private subnet group"
  }

  assert {
    condition     = aws_db_subnet_group.this.subnet_ids == toset(var.private_subnet_ids) || aws_db_subnet_group.this.subnet_ids == var.private_subnet_ids
    error_message = "RDS subnet group must use private subnets"
  }

  assert {
    condition = alltrue([
      for rule in aws_security_group.rds.ingress :
      !(contains(try(rule.cidr_blocks, []), "0.0.0.0/0") && rule.from_port <= 5432 && rule.to_port >= 5432)
    ])
    error_message = "RDS security group must not allow 0.0.0.0/0 on 5432"
  }
}

run "security_invariants_private_subnets_host_rds" {
  command = plan

  module {
    source = "./modules/network"
  }

  variables {
    name_prefix          = "issue-triage"
    vpc_cidr             = "10.0.0.0/16"
    availability_zones   = ["us-east-1a", "us-east-1b"]
    public_subnet_cidrs  = ["10.0.0.0/24", "10.0.1.0/24"]
    private_subnet_cidrs = ["10.0.10.0/24", "10.0.11.0/24"]
  }

  assert {
    condition     = length(aws_subnet.private) >= 2
    error_message = "network must provide at least two private subnets"
  }

  assert {
    condition = alltrue([
      for subnet in aws_subnet.private : subnet.map_public_ip_on_launch == false
    ])
    error_message = "private subnets used by RDS must set map_public_ip_on_launch=false"
  }
}

run "security_invariants_bedrock_policy_document_has_no_invoke_wildcard" {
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
    condition     = can(regex("data\\s+\"aws_iam_policy_document\"\\s+\"task\"", file("${path.module}/iam.tf")))
    error_message = "compute task role must declare aws_iam_policy_document.task"
  }

  assert {
    condition     = can(regex("bedrock:InvokeModel", file("${path.module}/iam.tf")))
    error_message = "task policy document must grant bedrock:InvokeModel"
  }

  assert {
    condition     = !can(regex("bedrock:InvokeModel[\\s\\S]{0,400}resources\\s*=\\s*\\[\\s*\"\\*\"\\s*\\]", file("${path.module}/iam.tf")))
    error_message = "aws_iam_policy_document must never emit Resource = \"*\" for bedrock:InvokeModel"
  }

  assert {
    condition = alltrue([
      for statement in jsondecode(aws_iam_role_policy.task.policy).Statement :
      !(
        contains(flatten([statement.Action]), "bedrock:InvokeModel") &&
        contains(flatten([statement.Resource]), "*")
      )
    ])
    error_message = "no statement whose Action includes bedrock:InvokeModel may have Resource = \"*\""
  }
}

run "security_invariants_demo_mode_true_matrix" {
  command = plan

  variables {
    demo_mode = true
  }

  assert {
    condition     = module.database.deletion_protection == false
    error_message = "demo_mode=true must set RDS deletion_protection=false"
  }

  assert {
    condition     = module.database.skip_final_snapshot == true
    error_message = "demo_mode=true must set RDS skip_final_snapshot=true"
  }
}

run "security_invariants_demo_mode_false_matrix" {
  command = plan

  variables {
    demo_mode = false
  }

  assert {
    condition     = module.database.deletion_protection == true
    error_message = "demo_mode=false must set RDS deletion_protection=true"
  }

  assert {
    condition     = module.database.skip_final_snapshot == false
    error_message = "demo_mode=false must set RDS skip_final_snapshot=false"
  }
}
