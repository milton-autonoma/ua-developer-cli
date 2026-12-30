terraform {
  required_version = ">= 1.10"
  backend "s3" {}
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}
provider "aws" {
  region = "us-east-1"
  allowed_account_ids = ["312978400530"]
  default_tags {
    tags = { Environment = "des", Context = var.context, Service = "SERVICE", ManagedBy = "terraform" }
  }
}
variable "context" { type = string }
variable "image" { type = string }
variable "execution_role" { type = string }
variable "subnets" { type = list(string) }
variable "security_group" { type = string }
locals {
  name = "RESOURCE_NAME"
}
resource "aws_ecr_repository" "api" {
  name                 = local.name
  image_tag_mutability = "IMMUTABLE"
}
resource "aws_cloudwatch_log_group" "api" {
  name              = "/ecs/${local.name}"
  retention_in_days = 7
}
resource "aws_ecs_task_definition" "api" {
  family                   = local.name
  skip_destroy             = true
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = "256"
  memory                   = "512"
  execution_role_arn       = var.execution_role
  container_definitions = jsonencode([{
    name = "api"
    image = var.image
    essential = true
    portMappings = [{ containerPort = 8080 }]
    healthCheck = {
      command = ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8080/health',timeout=3)"]
      interval = 15
      timeout = 5
      retries = 3
      startPeriod = 15
    }
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group = aws_cloudwatch_log_group.api.name
        awslogs-region = "us-east-1"
        awslogs-stream-prefix = "api"
      }
    }
  }])
}
resource "aws_ecs_service" "api" {
  name = local.name
  cluster = "ua-des-api-cluster"
  task_definition = aws_ecs_task_definition.api.arn
  desired_count = 1
  launch_type = "FARGATE"
  wait_for_steady_state = true
  network_configuration {
    subnets = var.subnets
    security_groups = [var.security_group]
    assign_public_ip = false
  }
  deployment_circuit_breaker {
    enable = true
    rollback = true
  }
}
output "repository" { value = aws_ecr_repository.api.repository_url }
output "revision" { value = aws_ecs_task_definition.api.arn }
