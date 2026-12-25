mock_provider "aws" {
  override_during = plan
}

variables {
  name_prefix              = "issue-triage"
  vpc_id                   = "vpc-0123456789abcdef0"
  private_subnet_ids       = ["subnet-private-a", "subnet-private-b"]
  api_security_group_id    = "sg-api"
  worker_security_group_id = "sg-worker"
  demo_mode                = false
}

run "rds_is_postgres_16_encrypted_private_with_backups" {
  command = plan

  assert {
    condition     = aws_db_instance.this.engine == "postgres"
    error_message = "RDS engine must be postgres"
  }

  assert {
    condition     = startswith(aws_db_instance.this.engine_version, "16")
    error_message = "RDS engine_version must start with 16"
  }

  assert {
    condition     = aws_db_instance.this.storage_encrypted == true
    error_message = "RDS storage must be encrypted"
  }

  assert {
    condition     = aws_db_instance.this.publicly_accessible == false
    error_message = "RDS must not be publicly accessible"
  }

  assert {
    condition     = aws_db_instance.this.backup_retention_period >= 7
    error_message = "RDS backup retention must be at least 7 days"
  }

  assert {
    condition     = aws_db_subnet_group.this.subnet_ids == toset(var.private_subnet_ids) || aws_db_subnet_group.this.subnet_ids == var.private_subnet_ids
    error_message = "RDS must be placed in the private subnet group"
  }

  assert {
    condition     = aws_db_instance.this.db_subnet_group_name == aws_db_subnet_group.this.name
    error_message = "RDS instance must use the private subnet group"
  }
}

run "rds_security_group_rejects_world_open_postgres" {
  command = plan

  assert {
    condition = alltrue([
      for rule in aws_security_group.rds.ingress :
      !(contains(try(rule.cidr_blocks, []), "0.0.0.0/0") && rule.from_port <= 5432 && rule.to_port >= 5432)
    ])
    error_message = "RDS security group must not allow 0.0.0.0/0 on 5432"
  }

  assert {
    condition = anytrue([
      for rule in aws_security_group.rds.ingress :
      contains(rule.security_groups, var.api_security_group_id) || contains(rule.security_groups, var.worker_security_group_id)
    ])
    error_message = "RDS ingress must be sourced from the compute or worker security group"
  }
}

run "secrets_manager_holds_database_connection" {
  command = plan

  assert {
    condition     = aws_secretsmanager_secret.database_url.name != ""
    error_message = "database module must create a Secrets Manager secret for the RDS connection"
  }

  assert {
    condition     = can(regex("output\\s+\"database_secret_arn\"", file("${path.module}/outputs.tf")))
    error_message = "database module must export the secret ARN identifier"
  }

  assert {
    condition = alltrue([
      for tf_file in fileset(path.module, "*.tf") :
      !can(regex("output\\s+\"[^\"]*(password|secret_value|database_url)[^\"]*\"", file("${path.module}/${tf_file}")))
    ])
    error_message = "database outputs must not include the secret value or password"
  }
}

run "demo_mode_false_sets_rds_protection" {
  command = plan

  variables {
    demo_mode = false
  }

  assert {
    condition     = aws_db_instance.this.deletion_protection == true
    error_message = "demo_mode=false must set deletion_protection=true"
  }

  assert {
    condition     = aws_db_instance.this.skip_final_snapshot == false
    error_message = "demo_mode=false must set skip_final_snapshot=false"
  }

  assert {
    condition     = aws_secretsmanager_secret.database_url.recovery_window_in_days == 30
    error_message = "demo_mode=false must keep the Secrets Manager recovery window at 30 days"
  }
}

run "demo_mode_true_sets_rds_teardown" {
  command = plan

  variables {
    demo_mode = true
  }

  assert {
    condition     = aws_db_instance.this.deletion_protection == false
    error_message = "demo_mode=true must set deletion_protection=false"
  }

  assert {
    condition     = aws_db_instance.this.skip_final_snapshot == true
    error_message = "demo_mode=true must set skip_final_snapshot=true"
  }

  assert {
    condition     = aws_secretsmanager_secret.database_url.recovery_window_in_days == 0
    error_message = "demo_mode=true must set the Secrets Manager recovery window to 0 days"
  }
}
