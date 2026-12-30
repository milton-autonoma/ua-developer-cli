# Opt-in: review IAM policy and protect the private GitHub environment first.
variable "enable_retirement_role" {
  type    = bool
  default = false
}

resource "aws_iam_role" "retirement" {
  count = var.enable_retirement_role ? 1 : 0
  name  = "ua-des-platform-retirement"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Principal = { Federated = data.aws_iam_openid_connect_provider.github.arn }
      Action = "sts:AssumeRoleWithWebIdentity"
      Condition = { StringEquals = {
        "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
        "token.actions.githubusercontent.com:sub" = "repo:milton-autonoma@324132402/ua-developer-cli@1518414512:environment:FACTORY_RETIRE_DES"
      } }
    }]
  })
}

resource "aws_iam_role_policy" "retirement" {
  count = var.enable_retirement_role ? 1 : 0
  name  = "retire-factory-des-only"
  role  = aws_iam_role.retirement[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["iam:GetOpenIDConnectProvider"], Resource = data.aws_iam_openid_connect_provider.github.arn },
      { Effect = "Allow", Action = ["iam:GetRole","iam:GetRolePolicy","iam:ListRolePolicies","iam:ListAttachedRolePolicies","iam:ListRoleTags","iam:ListInstanceProfilesForRole"], Resource = local.role_path },
      { Effect = "Allow", Action = ["iam:DeleteRole","iam:DeleteRolePolicy"], Resource = local.role_path, Condition = { StringEquals = { "iam:ResourceTag/Environment" = "des", "iam:ResourceTag/ManagedBy" = "terraform" } } },
      { Effect = "Allow", Action = ["ecr:DescribeRepositories","ecr:ListImages","ecr:DescribeImages","ecr:ListTagsForResource","ecr:GetRepositoryPolicy","ecr:GetLifecyclePolicy","ecr:DescribeImageScanFindings"], Resource = "arn:aws:ecr:${local.region}:${local.account}:repository/ua-des-*-api" },
      { Effect = "Allow", Action = ["ecr:BatchDeleteImage","ecr:DeleteRepository"], Resource = "arn:aws:ecr:${local.region}:${local.account}:repository/ua-des-*-api", Condition = { StringEquals = { "aws:ResourceTag/Environment" = "des", "aws:ResourceTag/ManagedBy" = "terraform" } } },
      { Effect = "Allow", Action = ["ecs:DescribeServices","ecs:ListTagsForResource"], Resource = "${local.ecs}:service/ua-des-api-cluster/ua-des-*-api" },
      { Effect = "Allow", Action = ["ecs:UpdateService","ecs:DeleteService"], Resource = "${local.ecs}:service/ua-des-api-cluster/ua-des-*-api", Condition = { StringEquals = { "aws:ResourceTag/Environment" = "des", "aws:ResourceTag/ManagedBy" = "terraform" }, BoolIfExists = { "ecs:auto-assign-public-ip" = "false", "ecs:enable-execute-command" = "false" } } },
      { Effect = "Allow", Action = ["ecs:ListTasks","ecs:DescribeTaskDefinition","ecs:ListTaskDefinitions","logs:DescribeLogGroups","ecr:GetRegistryScanningConfiguration","ec2:DescribeSubnets","ec2:DescribeSecurityGroups","ec2:DescribeVpcs"], Resource = "*" },
      { Effect = "Allow", Action = ["ecs:DescribeClusters"], Resource = "${local.ecs}:cluster/ua-des-api-cluster" },
      { Effect = "Allow", Action = ["ecs:ListTagsForResource"], Resource = "${local.ecs}:task-definition/ua-des-*-api:*" },
      { Effect = "Allow", Action = ["ecs:DeregisterTaskDefinition"], Resource = "${local.ecs}:task-definition/ua-des-*-api:*", Condition = { StringEquals = { "aws:ResourceTag/Environment" = "des", "aws:ResourceTag/ManagedBy" = "terraform" } } },
      { Effect = "Allow", Action = ["logs:ListTagsLogGroup","logs:ListTagsForResource"], Resource = "arn:aws:logs:${local.region}:${local.account}:log-group:/ecs/ua-des-*-api*" },
      { Effect = "Allow", Action = ["logs:DeleteLogGroup"], Resource = ["arn:aws:logs:${local.region}:${local.account}:log-group:/ecs/ua-des-*-api","arn:aws:logs:${local.region}:${local.account}:log-group:/ecs/ua-des-*-api:*"], Condition = { StringEquals = { "aws:ResourceTag/Environment" = "des", "aws:ResourceTag/ManagedBy" = "terraform" } } },
      { Effect = "Allow", Action = ["s3:ListBucket"], Resource = "arn:aws:s3:::${local.bucket}", Condition = { StringLike = { "s3:prefix" = ["des/ua-*/terraform.tfstate","des/ua-*/terraform.tfstate.tflock","bootstrap/des/ua-*/terraform.tfstate","bootstrap/des/ua-*/terraform.tfstate.tflock","env:/"] } } },
      { Effect = "Allow", Action = ["s3:GetObject","s3:PutObject"], Resource = ["arn:aws:s3:::${local.bucket}/des/ua-*/terraform.tfstate","arn:aws:s3:::${local.bucket}/des/ua-*/terraform.tfstate.tflock","arn:aws:s3:::${local.bucket}/bootstrap/des/ua-*/terraform.tfstate","arn:aws:s3:::${local.bucket}/bootstrap/des/ua-*/terraform.tfstate.tflock"] },
      { Effect = "Allow", Action = ["s3:DeleteObject"], Resource = ["arn:aws:s3:::${local.bucket}/des/ua-*/terraform.tfstate.tflock","arn:aws:s3:::${local.bucket}/bootstrap/des/ua-*/terraform.tfstate.tflock"] }
    ]
  })
}

output "retirement_role" {
  value = var.enable_retirement_role ? aws_iam_role.retirement[0].arn : null
}
