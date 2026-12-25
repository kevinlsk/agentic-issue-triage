variable "name_prefix" {
  type        = string
  description = "Name prefix applied to network resources."
}

variable "vpc_cidr" {
  type        = string
  description = "CIDR block for the stack VPC."
  default     = "10.0.0.0/16"
}

variable "availability_zones" {
  type        = list(string)
  description = "Availability zones used for public and private subnets."
  default     = ["us-east-1a", "us-east-1b"]
}

variable "public_subnet_cidrs" {
  type        = list(string)
  description = "CIDR blocks for public subnets that host the ALB and NAT gateway."
  default     = ["10.0.0.0/24", "10.0.1.0/24"]
}

variable "private_subnet_cidrs" {
  type        = list(string)
  description = "CIDR blocks for private subnets that host RDS and ECS tasks."
  default     = ["10.0.10.0/24", "10.0.11.0/24"]
}
