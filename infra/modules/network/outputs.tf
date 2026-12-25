output "vpc_id" {
  value       = aws_vpc.this.id
  description = "VPC identifier."
}

output "public_subnet_ids" {
  value       = aws_subnet.public[*].id
  description = "Public subnet identifiers for the ALB and NAT gateway."
}

output "private_subnet_ids" {
  value       = aws_subnet.private[*].id
  description = "Private subnet identifiers for RDS and ECS tasks."
}

output "private_subnet_availability_zones" {
  value       = aws_subnet.private[*].availability_zone
  description = "Availability zones assigned to private subnets."
}

output "public_subnet_availability_zones" {
  value       = aws_subnet.public[*].availability_zone
  description = "Availability zones assigned to public subnets."
}

output "alb_security_group_id" {
  value       = aws_security_group.alb.id
  description = "Security group identifier for the public load balancer."
}

output "api_security_group_id" {
  value       = aws_security_group.api.id
  description = "Security group identifier for API tasks."
}

output "worker_security_group_id" {
  value       = aws_security_group.worker.id
  description = "Security group identifier for worker tasks."
}
