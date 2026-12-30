terraform {
  required_version = ">= 1.10"
  required_providers {
    aws = {
      source = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
  backend "s3" {
    bucket = "ua-api-iac-tfstate-312978400530-us-east-1"
    key = "bootstrap/platform-factory/des/terraform.tfstate"
    region = "us-east-1"
    encrypt = true
    use_lockfile = true
  }
}
provider "aws" {
  region = "us-east-1"
  allowed_account_ids = ["312978400530"]
}
locals {
  account = "312978400530"
  region = "us-east-1"
  bucket = "ua-api-iac-tfstate-312978400530-us-east-1"
  role_path = "arn:aws:iam::${local.account}:role/ua/factory/des/ua-des-*"
  service = "$${aws:PrincipalTag/Service}"
  resource = "$${aws:PrincipalTag/ResourceName}"
  ecr = "arn:aws:ecr:${local.region}:${local.account}:repository/${local.resource}"
  ecs = "arn:aws:ecs:${local.region}:${local.account}"
  task = "${local.ecs}:task-definition/${local.resource}:*"
  log = "arn:aws:logs:${local.region}:${local.account}:log-group:/ecs/${local.resource}"
  state = "arn:aws:s3:::${local.bucket}/des/${local.service}/terraform.tfstate"
}
data "aws_iam_openid_connect_provider" "github" {
  url = "https://token.actions.githubusercontent.com"
}
# Upper bound for both generated execution and delivery roles. They also need
# their own narrower inline policy. This boundary cannot be changed by Factory.
resource "aws_iam_policy" "service_boundary" {
  name = "ua-des-factory-service-boundary"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["ecr:GetAuthorizationToken","ecr:GetRegistryScanningConfiguration","logs:DescribeLogGroups","ec2:DescribeSubnets","ec2:DescribeSecurityGroups","ec2:DescribeVpcs","ecs:DescribeTaskDefinition","ecs:ListTaskDefinitions"], Resource = "*" },
      { Effect = "Allow", Action = ["ecr:CreateRepository","ecr:DescribeRepositories","ecr:ListTagsForResource","ecr:TagResource","ecr:UntagResource","ecr:GetRepositoryPolicy","ecr:GetLifecyclePolicy","ecr:DescribeImageScanFindings","ecr:DescribeImages","ecr:ListImages","ecr:BatchCheckLayerAvailability","ecr:InitiateLayerUpload","ecr:UploadLayerPart","ecr:CompleteLayerUpload","ecr:PutImage","ecr:BatchGetImage","ecr:GetDownloadUrlForLayer","ecr:PutImageTagMutability","ecr:PutImageScanningConfiguration"], Resource = local.ecr },
      { Effect = "Allow", Action = ["logs:CreateLogGroup","logs:PutRetentionPolicy","logs:ListTagsLogGroup","logs:ListTagsForResource","logs:TagLogGroup","logs:UntagLogGroup","logs:TagResource","logs:UntagResource","logs:CreateLogStream","logs:PutLogEvents"], Resource = [local.log, "${local.log}:*"] },
      { Effect = "Allow", Action = ["ecs:DescribeClusters"], Resource = "${local.ecs}:cluster/ua-des-api-cluster" },
      { Effect = "Allow", Action = ["ecs:RegisterTaskDefinition"], Resource = local.task, Condition = { StringEquals = { "aws:RequestTag/Service" = local.service, "aws:RequestTag/Environment" = "des" } } },
      { Effect = "Allow", Action = ["ecs:CreateService","ecs:UpdateService"], Resource = "${local.ecs}:service/ua-des-api-cluster/${local.resource}", Condition = { ArnEquals = { "ecs:cluster" = "${local.ecs}:cluster/ua-des-api-cluster" }, ArnLikeIfExists = { "ecs:task-definition" = local.task }, BoolIfExists = { "ecs:auto-assign-public-ip" = "false", "ecs:enable-execute-command" = "false" } } },
      { Effect = "Allow", Action = ["ecs:DescribeServices","ecs:ListTagsForResource","ecs:TagResource","ecs:UntagResource"], Resource = ["${local.ecs}:service/ua-des-api-cluster/${local.resource}",local.task] },
      { Effect = "Allow", Action = ["iam:GetRole","iam:PassRole"], Resource = "arn:aws:iam::${local.account}:role/ua/factory/des/${local.resource}-execution" },
      { Effect = "Allow", Action = ["s3:ListBucket"], Resource = "arn:aws:s3:::${local.bucket}", Condition = { StringLike = { "s3:prefix" = ["des/${local.service}/terraform.tfstate","des/${local.service}/terraform.tfstate.tflock","env:/"] } } },
      { Effect = "Allow", Action = ["s3:GetObject","s3:PutObject"], Resource = [local.state,"${local.state}.tflock"] },
      { Effect = "Allow", Action = ["s3:DeleteObject"], Resource = "${local.state}.tflock" }
    ]
  })
}
resource "aws_iam_role" "factory" {
  name = "ua-des-platform-factory"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Principal = { Federated = data.aws_iam_openid_connect_provider.github.arn }
      Action = "sts:AssumeRoleWithWebIdentity"
      Condition = { StringEquals = {
        "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
        "token.actions.githubusercontent.com:sub" = "repo:milton-autonoma@324132402/ua-developer-cli@1518414512:environment:FACTORY_DES"
      } }
    }]
  })
}
resource "aws_iam_role_policy" "factory" {
  role = aws_iam_role.factory.id
  name = "create-bounded-service-roles"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["iam:GetOpenIDConnectProvider"], Resource = data.aws_iam_openid_connect_provider.github.arn },
      { Effect = "Allow", Action = ["iam:CreateRole"], Resource = local.role_path, Condition = { StringEquals = { "iam:PermissionsBoundary" = aws_iam_policy.service_boundary.arn, "aws:RequestTag/Environment" = "des" } } },
      { Effect = "Allow", Action = ["iam:TagRole","iam:PutRolePolicy","iam:GetRole","iam:GetRolePolicy","iam:ListRolePolicies","iam:ListAttachedRolePolicies","iam:ListRoleTags","iam:ListInstanceProfilesForRole"], Resource = local.role_path },
      { Effect = "Allow", Action = ["s3:ListBucket"], Resource = "arn:aws:s3:::${local.bucket}", Condition = { StringLike = { "s3:prefix" = ["bootstrap/des/ua-*/terraform.tfstate","bootstrap/des/ua-*/terraform.tfstate.tflock","env:/"] } } },
      { Effect = "Allow", Action = ["s3:GetObject","s3:PutObject"], Resource = ["arn:aws:s3:::${local.bucket}/bootstrap/des/ua-*/terraform.tfstate","arn:aws:s3:::${local.bucket}/bootstrap/des/ua-*/terraform.tfstate.tflock"] },
      { Effect = "Allow", Action = ["s3:DeleteObject"], Resource = "arn:aws:s3:::${local.bucket}/bootstrap/des/ua-*/terraform.tfstate.tflock" }
    ]
  })
}
output "factory_role" { value = aws_iam_role.factory.arn }
output "service_boundary" { value = aws_iam_policy.service_boundary.arn }
