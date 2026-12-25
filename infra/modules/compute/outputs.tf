output "cluster_name" {
  value       = aws_ecs_cluster.this.name
  description = "ECS cluster name."
}

output "service_name" {
  value       = aws_ecs_service.api.name
  description = "ECS API service name."
}

output "worker_service_name" {
  value       = aws_ecs_service.worker.name
  description = "ECS worker service name."
}

output "service_subnet_ids" {
  value       = var.private_subnet_ids
  description = "Private subnet identifiers used by API and worker services."
}

output "task_role_policy_json" {
  value       = local.task_policy_json
  description = "Task role policy JSON scoped to configured Bedrock model ARNs."
}
