mock_provider "aws" {
  override_during = plan
}

variables {
  name_prefix          = "issue-triage"
  vpc_cidr             = "10.0.0.0/16"
  availability_zones   = ["us-east-1a", "us-east-1b"]
  public_subnet_cidrs  = ["10.0.0.0/24", "10.0.1.0/24"]
  private_subnet_cidrs = ["10.0.10.0/24", "10.0.11.0/24"]
}

run "network_creates_vpc_and_private_subnets" {
  command = plan

  assert {
    condition     = aws_vpc.this.cidr_block == "10.0.0.0/16"
    error_message = "network module must create an aws_vpc"
  }

  assert {
    condition     = length(aws_subnet.private) >= 2
    error_message = "network module must create at least two private subnets"
  }

  assert {
    condition = alltrue([
      for subnet in aws_subnet.private : subnet.map_public_ip_on_launch == false
    ])
    error_message = "private subnets must set map_public_ip_on_launch=false"
  }

  assert {
    condition     = length(aws_subnet.private) >= 2
    error_message = "network must export private subnet ids for RDS and ECS wiring"
  }

  assert {
    condition     = can(regex("output\\s+\"vpc_id\"", file("${path.module}/outputs.tf")))
    error_message = "network must export vpc_id"
  }

  assert {
    condition     = can(regex("output\\s+\"private_subnet_ids\"", file("${path.module}/outputs.tf")))
    error_message = "network must export private_subnet_ids"
  }
}

run "network_places_subnets_in_requested_availability_zones" {
  command = plan

  variables {
    availability_zones = ["eu-west-2a", "eu-west-2b"]
  }

  assert {
    condition     = aws_subnet.private[0].availability_zone == "eu-west-2a" && aws_subnet.private[1].availability_zone == "eu-west-2b"
    error_message = "private subnets must use the requested availability zones"
  }

  assert {
    condition     = aws_subnet.public[0].availability_zone == "eu-west-2a" && aws_subnet.public[1].availability_zone == "eu-west-2b"
    error_message = "public subnets must use the requested availability zones"
  }
}
