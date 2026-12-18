# Rights of the CI roles in ci_roles.tf. Rules (#32): aws_iam_policy_document
# only, no managed policies, no `*` in actions, `*` resources only where the
# service has nothing narrower (with a comment), iam:PassRole limited by
# iam:PassedToService.
#
# Scope today is what the bootstrap stack manages. Each stack or resource kind
# added later extends ci_infra_read (plan + apply) and ci_apply.

locals {
  account_arn_part = "${var.region}:${var.aws_account_id}"
  state_bucket_arn = "arn:aws:s3:::${local.state_bucket_name}"
  # Every role this project creates is named <project>-<env>-...
  project_role_arns = "arn:aws:iam::${var.aws_account_id}:role/${var.project}-${var.environment}-*"
  github_oidc_arn   = "arn:aws:iam::${var.aws_account_id}:oidc-provider/${local.github_oidc_host}"

  # What `tofu plan` needs to refresh the bootstrap stack. Shared by plan and apply.
  ci_infra_read = {
    StateBucketConfigRead = {
      resources = [local.state_bucket_arn]
      actions = [
        "s3:GetAccelerateConfiguration",
        "s3:GetBucketAcl",
        "s3:GetBucketCORS",
        "s3:GetBucketLocation",
        "s3:GetBucketLogging",
        "s3:GetBucketObjectLockConfiguration",
        "s3:GetBucketOwnershipControls",
        "s3:GetBucketPolicy",
        "s3:GetBucketPublicAccessBlock",
        "s3:GetBucketRequestPayment",
        "s3:GetBucketTagging",
        "s3:GetBucketVersioning",
        "s3:GetBucketWebsite",
        "s3:GetEncryptionConfiguration",
        "s3:GetLifecycleConfiguration",
        "s3:GetReplicationConfiguration",
        "s3:ListBucket",
      ]
    }
    StateRead = {
      resources = ["${local.state_bucket_arn}/*"]
      actions   = ["s3:GetObject"]
    }
    StateKeyRead = {
      resources = [aws_kms_key.state.arn]
      # Decrypt reads state; GenerateDataKey encrypts the lockfile (SSE-KMS).
      actions = [
        "kms:Decrypt",
        "kms:DescribeKey",
        "kms:GenerateDataKey",
        "kms:GetKeyPolicy",
        "kms:GetKeyRotationStatus",
        "kms:ListResourceTags",
      ]
    }
    KmsAliasesRead = {
      # kms:ListAliases supports no resource-level permissions.
      resources = ["*"]
      actions   = ["kms:ListAliases"]
    }
    ProjectRolesRead = {
      resources = [local.project_role_arns]
      actions = [
        "iam:GetRole",
        "iam:GetRolePolicy",
        "iam:ListAttachedRolePolicies",
        "iam:ListInstanceProfilesForRole",
        "iam:ListRolePolicies",
      ]
    }
    GitHubOidcProviderRead = {
      resources = [local.github_oidc_arn]
      actions   = ["iam:GetOpenIDConnectProvider"]
    }
  }

  ci_policies = {
    plan        = data.aws_iam_policy_document.ci_plan.json
    apply       = data.aws_iam_policy_document.ci_apply.json
    test_runner = data.aws_iam_policy_document.ci_test_runner.json
  }
}

data "aws_iam_policy_document" "ci_plan" {
  dynamic "statement" {
    for_each = local.ci_infra_read

    content {
      sid       = statement.key
      effect    = "Allow"
      actions   = statement.value.actions
      resources = statement.value.resources
    }
  }

  # tofu plan takes the S3 lock (use_lockfile): a <key>.tflock object.
  statement {
    sid       = "StateLock"
    effect    = "Allow"
    actions   = ["s3:DeleteObject", "s3:PutObject"]
    resources = ["${local.state_bucket_arn}/*.tflock"]
  }
}

data "aws_iam_policy_document" "ci_apply" {
  dynamic "statement" {
    for_each = local.ci_infra_read

    content {
      sid       = statement.key
      effect    = "Allow"
      actions   = statement.value.actions
      resources = statement.value.resources
    }
  }

  statement {
    sid       = "StateWrite"
    effect    = "Allow"
    actions   = ["s3:DeleteObject", "s3:PutObject"]
    resources = ["${local.state_bucket_arn}/*"]
  }

  # No s3:DeleteBucket: the state bucket is never destroyed by CI.
  statement {
    sid    = "StateBucketManage"
    effect = "Allow"
    actions = [
      "s3:CreateBucket",
      "s3:DeleteBucketPolicy",
      "s3:PutBucketOwnershipControls",
      "s3:PutBucketPolicy",
      "s3:PutBucketPublicAccessBlock",
      "s3:PutBucketTagging",
      "s3:PutBucketVersioning",
      "s3:PutEncryptionConfiguration",
    ]
    resources = [local.state_bucket_arn]
  }

  # No kms:PutKeyPolicy or kms:ScheduleKeyDeletion: CI can't take over or
  # destroy the state key.
  statement {
    sid    = "StateKeyManage"
    effect = "Allow"
    actions = [
      "kms:CreateAlias",
      "kms:DeleteAlias",
      "kms:EnableKeyRotation",
      "kms:TagResource",
      "kms:UntagResource",
      "kms:UpdateAlias",
      "kms:UpdateKeyDescription",
    ]
    resources = [
      aws_kms_key.state.arn,
      "arn:aws:kms:${local.account_arn_part}:${aws_kms_alias.state.name}",
    ]
  }

  statement {
    sid    = "ProjectRolesManage"
    effect = "Allow"
    actions = [
      "iam:CreateRole",
      "iam:DeleteRole",
      "iam:DeleteRolePolicy",
      "iam:PutRolePolicy",
      "iam:TagRole",
      "iam:UntagRole",
      "iam:UpdateAssumeRolePolicy",
      "iam:UpdateRole",
      "iam:UpdateRoleDescription",
    ]
    resources = [local.project_role_arns]
  }

  statement {
    sid    = "GitHubOidcProviderManage"
    effect = "Allow"
    actions = [
      "iam:AddClientIDToOpenIDConnectProvider",
      "iam:CreateOpenIDConnectProvider",
      "iam:DeleteOpenIDConnectProvider",
      "iam:RemoveClientIDFromOpenIDConnectProvider",
      "iam:TagOpenIDConnectProvider",
      "iam:UntagOpenIDConnectProvider",
      "iam:UpdateOpenIDConnectProviderThumbprint",
    ]
    resources = [local.github_oidc_arn]
  }

  # Lambda execution roles (cost-guard, #37) are project roles handed to Lambda.
  statement {
    sid       = "PassProjectRolesToLambda"
    effect    = "Allow"
    actions   = ["iam:PassRole"]
    resources = [local.project_role_arns]

    condition {
      test     = "StringEquals"
      variable = "iam:PassedToService"
      values   = ["lambda.amazonaws.com"]
    }
  }
}

# Cloud tests and evals (#29): invoke services, read test config, and write or
# delete test-scoped data under the test-runs/ prefix. Nothing that deploys,
# changes or deletes infrastructure.
data "aws_iam_policy_document" "ci_test_runner" {
  statement {
    sid    = "TestConfigRead"
    effect = "Allow"
    actions = [
      "ssm:GetParameter",
      "ssm:GetParameters",
      "ssm:GetParametersByPath",
    ]
    resources = ["arn:aws:ssm:${local.account_arn_part}:parameter/${var.project}/${var.environment}/*"]
  }

  statement {
    sid       = "InvokeFunctions"
    effect    = "Allow"
    actions   = ["lambda:InvokeFunction"]
    resources = ["arn:aws:lambda:${local.account_arn_part}:function:${var.project}-${var.environment}-*"]
  }

  statement {
    sid       = "StartStateMachines"
    effect    = "Allow"
    actions   = ["states:StartExecution", "states:StartSyncExecution"]
    resources = ["arn:aws:states:${local.account_arn_part}:stateMachine:${var.project}-${var.environment}-*"]
  }

  statement {
    sid    = "WatchExecutions"
    effect = "Allow"
    actions = [
      "states:DescribeExecution",
      "states:GetExecutionHistory",
      "states:StopExecution",
    ]
    resources = ["arn:aws:states:${local.account_arn_part}:execution:${var.project}-${var.environment}-*:*"]
  }

  statement {
    sid    = "TestDataWrite"
    effect = "Allow"
    actions = [
      "s3:DeleteObject",
      "s3:GetObject",
      "s3:PutObject",
      "s3:PutObjectTagging",
    ]
    resources = ["arn:aws:s3:::${var.project}-${var.environment}-*/test-runs/*"]
  }

  # The leaked-data sweeper lists test-runs/ only.
  statement {
    sid       = "TestDataList"
    effect    = "Allow"
    actions   = ["s3:ListBucket"]
    resources = ["arn:aws:s3:::${var.project}-${var.environment}-*"]

    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = ["test-runs/*"]
    }
  }
}

resource "aws_iam_role_policy" "ci" {
  for_each = local.ci_policies

  name   = "ci-${each.key}"
  role   = aws_iam_role.ci[each.key].name
  policy = each.value
}
