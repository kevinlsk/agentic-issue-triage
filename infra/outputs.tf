output "vpc_id" {
  value       = module.network.vpc_id
  description = "VPC identifier for the triage stack."
}

output "rds_endpoint" {
  value       = module.database.rds_endpoint
  description = "RDS PostgreSQL endpoint hostname."
}

output "cluster_name" {
  value       = module.compute.cluster_name
  description = "ECS cluster name."
}

output "service_name" {
  value       = module.compute.service_name
  description = "ECS API service name."
}
