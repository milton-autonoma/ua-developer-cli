terraform {
  required_version = ">= 1.10"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
  backend "s3" {
    bucket = "ua-api-iac-tfstate-312978400530-us-east-1"
    key = "bootstrap/des/SERVICE/terraform.tfstate"
    region = "us-east-1"
    encrypt = true
    use_lockfile = true
  }
}
provider "aws" {
  region = "us-east-1"
  allowed_account_ids = ["312978400530"]
  default_tags {
    tags = { Environment = "des", Context = "CONTEXT", Service = "SERVICE", ResourceName = "RESOURCE_NAME", ManagedBy = "terraform" }
  }
}
variable "service_boundary_arn" {
  type = string
  default = null
}
variable "oidc_subject" {
  type = string
  validation {
    condition = can(regex("^repo:OWNER@[0-9]+/SERVICE@[0-9]+:environment:DES$", var.oidc_subject))
    error_message = "Se requiere el subject inmutable del repositorio DES."
  }
}
variable "service_role_path" {
  type = string
  default = "/"
}
locals {
  account = "312978400530"
  region = "us-east-1"
  resource_name = "RESOURCE_NAME"
  repo = "OWNER/SERVICE"
  bucket = "ua-api-iac-tfstate-312978400530-us-east-1"
  state_key = "des/SERVICE/terraform.tfstate"
  ecr = "arn:aws:ecr:${local.region}:${local.account}:repository/${local.resource_name}"
  logs = "arn:aws:logs:${local.region}:${local.account}:log-group:/ecs/${local.resource_name}"
  ecs = "arn:aws:ecs:${local.region}:${local.account}"
  service_arn = "${local.ecs}:service/ua-des-api-cluster/${local.resource_name}"
  task_arn = "${local.ecs}:task-definition/${local.resource_name}:*"
}
data "aws_iam_openid_connect_provider" "github" {
  url = "https://token.actions.githubusercontent.com"
}
resource "aws_iam_role" "execution" {
  name = "ROLE_PREFIX-execution"
  permissions_boundary = var.service_boundary_arn
  path = var.service_role_path
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "ecs-tasks.amazonaws.com" }, Action = "sts:AssumeRole", Condition = { StringEquals = { "aws:SourceAccount" = local.account }, ArnLike = { "aws:SourceArn" = "${local.ecs}:*" } } }]
  })
}
resource "aws_iam_role_policy" "execution" {
  name = "pull-and-log-pilot"
  role = aws_iam_role.execution.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["ecr:GetAuthorizationToken"], Resource = "*" },
      { Effect = "Allow", Action = ["ecr:BatchCheckLayerAvailability","ecr:GetDownloadUrlForLayer","ecr:BatchGetImage"], Resource = local.ecr },
      { Effect = "Allow", Action = ["logs:CreateLogStream","logs:PutLogEvents"], Resource = "${local.logs}:log-stream:*" }
    ]
  })
}
resource "aws_iam_role" "github" {
  name = "ROLE_PREFIX-github-delivery"
  permissions_boundary = var.service_boundary_arn
  path = var.service_role_path
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Principal = { Federated = data.aws_iam_openid_connect_provider.github.arn }
      Action = "sts:AssumeRoleWithWebIdentity"
      Condition = { StringEquals = {
        "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com",
        "token.actions.githubusercontent.com:sub" = var.oidc_subject
      } }
    }]
  })
}
resource "aws_iam_role_policy" "github" {
  name = "manage-pilot-only"
  role = aws_iam_role.github.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["s3:ListBucket"], Resource = "arn:aws:s3:::${local.bucket}", Condition = { StringLike = { "s3:prefix" = [local.state_key, "${local.state_key}.tflock", "env:/"] } } },
      { Effect = "Allow", Action = ["s3:GetObject","s3:PutObject"], Resource = ["arn:aws:s3:::${local.bucket}/${local.state_key}","arn:aws:s3:::${local.bucket}/${local.state_key}.tflock"] },
      { Effect = "Allow", Action = ["s3:DeleteObject"], Resource = "arn:aws:s3:::${local.bucket}/${local.state_key}.tflock" },
      { Effect = "Allow", Action = ["ecr:GetAuthorizationToken","ecr:GetRegistryScanningConfiguration","logs:DescribeLogGroups","ec2:DescribeSubnets","ec2:DescribeSecurityGroups","ec2:DescribeVpcs","ecs:DescribeTaskDefinition","ecs:ListTaskDefinitions"], Resource = "*" },
      { Effect = "Allow", Action = ["ecr:CreateRepository","ecr:DescribeRepositories","ecr:ListTagsForResource","ecr:TagResource","ecr:UntagResource","ecr:GetRepositoryPolicy","ecr:GetLifecyclePolicy","ecr:DescribeImageScanFindings","ecr:DescribeImages","ecr:ListImages","ecr:BatchCheckLayerAvailability","ecr:InitiateLayerUpload","ecr:UploadLayerPart","ecr:CompleteLayerUpload","ecr:PutImage","ecr:BatchGetImage","ecr:GetDownloadUrlForLayer","ecr:PutImageTagMutability","ecr:PutImageScanningConfiguration"], Resource = local.ecr },
      { Effect = "Allow", Action = ["logs:CreateLogGroup","logs:PutRetentionPolicy","logs:ListTagsLogGroup","logs:ListTagsForResource","logs:TagLogGroup","logs:UntagLogGroup","logs:TagResource","logs:UntagResource"], Resource = [local.logs,"${local.logs}:*"] },
      { Effect = "Allow", Action = ["ecs:DescribeClusters"], Resource = "${local.ecs}:cluster/ua-des-api-cluster" },
      { Effect = "Allow", Action = ["ecs:RegisterTaskDefinition"], Resource = local.task_arn, Condition = { StringEquals = { "aws:RequestTag/Service" = "SERVICE", "aws:RequestTag/Environment" = "des" } } },
      { Effect = "Allow", Action = ["ecs:CreateService","ecs:UpdateService"], Resource = local.service_arn, Condition = { ArnEquals = { "ecs:cluster" = "${local.ecs}:cluster/ua-des-api-cluster" }, ArnLikeIfExists = { "ecs:task-definition" = local.task_arn }, BoolIfExists = { "ecs:auto-assign-public-ip" = "false", "ecs:enable-execute-command" = "false" } } },
      { Effect = "Allow", Action = ["ecs:DescribeServices"], Resource = local.service_arn },
      { Effect = "Allow", Action = ["ecs:ListTagsForResource","ecs:TagResource","ecs:UntagResource"], Resource = [local.service_arn,local.task_arn] },
      { Effect = "Allow", Action = ["iam:PassRole"], Resource = aws_iam_role.execution.arn, Condition = { StringEquals = { "iam:PassedToService" = "ecs-tasks.amazonaws.com" } } },
      { Effect = "Allow", Action = ["iam:GetRole"], Resource = aws_iam_role.execution.arn }
    ]
  })
}
output "des_role" { value = aws_iam_role.github.arn }
output "execution_role" { value = aws_iam_role.execution.arn }
