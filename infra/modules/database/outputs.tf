output "rds_endpoint" {
  value       = aws_db_instance.this.address
  description = "RDS PostgreSQL endpoint hostname."
}

output "database_secret_arn" {
  value       = aws_secretsmanager_secret.database_url.arn
  description = "Secrets Manager ARN for the database connection URL."
}

output "db_subnet_ids" {
  value       = aws_db_subnet_group.this.subnet_ids
  description = "Subnet identifiers attached to the RDS subnet group."
}

output "deletion_protection" {
  value       = aws_db_instance.this.deletion_protection
  description = "RDS deletion protection flag."
}

output "skip_final_snapshot" {
  value       = aws_db_instance.this.skip_final_snapshot
  description = "RDS skip final snapshot flag."
}

output "secret_recovery_window_in_days" {
  value       = aws_secretsmanager_secret.database_url.recovery_window_in_days
  description = "Secrets Manager recovery window for the database URL secret."
}

output "rds_security_group_id" {
  value       = aws_security_group.rds.id
  description = "Security group identifier attached to the RDS instance."
}
