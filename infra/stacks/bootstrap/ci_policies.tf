# Rights of the CI roles in ci_roles.tf. Rules (#32): aws_iam_policy_document
# only, no AWS-managed policies, no `*` in actions, `*` resources only where the
# service has nothing narrower (with a comment), iam:PassRole limited by
# iam:PassedToService.
#
# This file holds what the bootstrap stack itself needs, and what every stack does:
# state, roles, functions and their log groups. The other stacks' rights are in
# ci_stack_policies.tf.

locals {
  account_arn_part = "${var.region}:${var.aws_account_id}"
  state_bucket_arn = "arn:aws:s3:::${local.state_bucket_name}"
  # Every role this project creates is named <name_prefix>-...
  project_role_arns = "arn:aws:iam::${var.aws_account_id}:role/${local.name_prefix}-*"
  github_oidc_arn   = "arn:aws:iam::${var.aws_account_id}:oidc-provider/${local.github_oidc_host}"

  # Spending cap (budget.tf, cost_guard.tf).
  budget_arns               = "arn:aws:budgets::${var.aws_account_id}:budget/${local.name_prefix}-*"
  anomaly_subscription_arns = "arn:aws:ce::${var.aws_account_id}:anomalysubscription/*"
  anomaly_arns              = ["arn:aws:ce::${var.aws_account_id}:anomalymonitor/*", local.anomaly_subscription_arns]
  project_topic_arns        = "arn:aws:sns:${local.account_arn_part}:${local.name_prefix}-*"
  project_function_arns     = "arn:aws:lambda:${local.account_arn_part}:function:${local.name_prefix}-*"
  function_log_group_arn    = "arn:aws:logs:${local.account_arn_part}:log-group:/aws/lambda/${local.name_prefix}-*"

  # What `tofu plan` needs to refresh the bootstrap stack, and the IAM policy
  # gate that runs on its plan JSON. Shared by plan and apply.
  ci_infra_read = {
    # The IAM Access Analyzer validator (#61). Both actions only analyse the
    # policy text they are sent and support no resource-level permissions.
    IamPolicyValidator = {
      resources = ["*"]
      actions   = ["access-analyzer:CheckNoNewAccess", "access-analyzer:ValidatePolicy"]
    }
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
    BudgetRead = {
      resources = [local.budget_arns]
      actions   = ["budgets:ListTagsForResource", "budgets:ViewBudget"]
    }
    AnomalyDetectionRead = {
      resources = local.anomaly_arns
      actions   = ["ce:GetAnomalyMonitors", "ce:GetAnomalySubscriptions", "ce:ListTagsForResource"]
    }
    AlarmTopicRead = {
      # Subscription ARNs are <topic arn>:<id>, so this pattern covers them too.
      resources = [local.project_topic_arns]
      actions   = ["sns:GetSubscriptionAttributes", "sns:GetTopicAttributes", "sns:ListTagsForResource"]
    }
    FunctionsRead = {
      resources = [local.project_function_arns]
      actions = [
        "lambda:GetFunction",
        "lambda:GetFunctionCodeSigningConfig",
        "lambda:GetPolicy",
        "lambda:ListVersionsByFunction",
      ]
    }
    LogGroupsList = {
      # DescribeLogGroups authorises against the log-group:* pattern.
      resources = ["arn:aws:logs:${local.account_arn_part}:log-group:*"]
      actions   = ["logs:DescribeLogGroups"]
    }
    FunctionLogGroupsRead = {
      resources = [local.function_log_group_arn]
      actions   = ["logs:ListTagsForResource"]
    }
    ModelAgreementsRead = {
      # Neither action supports resource-level permissions.
      resources = ["*"]
      actions   = ["bedrock:GetFoundationModelAvailability", "bedrock:ListFoundationModelAgreementOffers"]
    }
    CostGuardDenyPolicyRead = {
      resources = [local.cost_guard_deny_policy_arn]
      actions   = ["iam:GetPolicy", "iam:GetPolicyVersion", "iam:ListPolicyTags", "iam:ListPolicyVersions"]
    }
    AlertsKeyRead = {
      resources = [aws_kms_key.alerts.arn]
      actions = [
        "kms:DescribeKey",
        "kms:GetKeyPolicy",
        "kms:GetKeyRotationStatus",
        "kms:ListResourceTags",
      ]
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
      "s3:PutLifecycleConfiguration",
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

  # Spending cap (budget.tf, cost_guard.tf). Deleting a budget is ModifyBudget.
  statement {
    sid       = "BudgetManage"
    effect    = "Allow"
    actions   = ["budgets:ModifyBudget", "budgets:TagResource", "budgets:UntagResource"]
    resources = [local.budget_arns]
  }

  statement {
    sid    = "AnomalyDetectionManage"
    effect = "Allow"
    # Subscriptions only: the per-service monitor is AWS's default (budget.tf).
    actions = [
      "ce:CreateAnomalySubscription",
      "ce:DeleteAnomalySubscription",
      "ce:TagResource",
      "ce:UntagResource",
      "ce:UpdateAnomalySubscription",
    ]
    resources = [local.anomaly_subscription_arns]
  }

  statement {
    sid    = "AlarmTopicManage"
    effect = "Allow"
    actions = [
      "sns:CreateTopic",
      "sns:DeleteTopic",
      "sns:SetSubscriptionAttributes",
      "sns:SetTopicAttributes",
      "sns:Subscribe",
      "sns:TagResource",
      "sns:Unsubscribe",
      "sns:UntagResource",
    ]
    resources = [local.project_topic_arns]
  }

  statement {
    sid    = "FunctionsManage"
    effect = "Allow"
    actions = [
      "lambda:AddPermission",
      "lambda:CreateFunction",
      "lambda:DeleteFunction",
      "lambda:RemovePermission",
      "lambda:TagResource",
      "lambda:UntagResource",
      "lambda:UpdateFunctionCode",
      "lambda:UpdateFunctionConfiguration",
    ]
    resources = [local.project_function_arns]
  }

  statement {
    sid    = "FunctionLogGroupsManage"
    effect = "Allow"
    actions = [
      "logs:CreateLogGroup",
      "logs:DeleteLogGroup",
      "logs:DeleteRetentionPolicy",
      "logs:PutRetentionPolicy",
      "logs:TagResource",
      "logs:UntagResource",
    ]
    resources = [local.function_log_group_arn]
  }

  # kms:CreateKey supports no resource-level permissions. Needed only if the
  # alerts key is ever replaced.
  statement {
    sid       = "AlertsKeyCreate"
    effect    = "Allow"
    actions   = ["kms:CreateKey"]
    resources = ["*"]
  }

  # The alerts key only; the state key's policy stays out of CI's reach.
  statement {
    sid    = "AlertsKeyManage"
    effect = "Allow"
    actions = [
      "kms:CreateAlias",
      "kms:DeleteAlias",
      "kms:EnableKeyRotation",
      "kms:PutKeyPolicy",
      "kms:TagResource",
      "kms:UntagResource",
      "kms:UpdateAlias",
      "kms:UpdateKeyDescription",
    ]
    resources = [
      aws_kms_key.alerts.arn,
      "arn:aws:kms:${local.account_arn_part}:${aws_kms_alias.alerts.name}",
    ]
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

  # Creating the deny policy is harmless; changing its document is denied
  # below, so that takes the owner's SSO.
  statement {
    sid       = "CostGuardDenyPolicyCreate"
    effect    = "Allow"
    actions   = ["iam:CreatePolicy", "iam:TagPolicy", "iam:UntagPolicy"]
    resources = [local.cost_guard_deny_policy_arn]
  }

  # The reset task is the only way to lift the cost-guard deny (#42 story 66),
  # yet the guard spares this role. So it may not detach the deny policy from
  # any role, change or delete the policy, nor add or remove the mark. Deny
  # statements may use `*` resources: the guard targets project-tagged roles
  # of any name. Inline policies need no Deny since #63: an inline Allow can't
  # outweigh the managed Deny.
  statement {
    sid       = "KeepCostGuardDeny"
    effect    = "Deny"
    actions   = ["iam:DetachRolePolicy"]
    resources = [local.all_role_arns]

    condition {
      test     = "ArnEquals"
      variable = "iam:PolicyARN"
      values   = [local.cost_guard_deny_policy_arn]
    }
  }

  statement {
    sid    = "KeepCostGuardDenyPolicy"
    effect = "Deny"
    actions = [
      "iam:CreatePolicyVersion",
      "iam:DeletePolicy",
      "iam:DeletePolicyVersion",
      "iam:SetDefaultPolicyVersion",
    ]
    resources = [local.cost_guard_deny_policy_arn]
  }

  statement {
    sid       = "KeepCostGuardMark"
    effect    = "Deny"
    actions   = ["iam:TagRole", "iam:UntagRole"]
    resources = [local.all_role_arns]

    condition {
      test     = "ForAnyValue:StringEquals"
      variable = "aws:TagKeys"
      values   = [local.cost_guard_denied_tag]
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

  # Cloud tests sign in as test users, whose passwords are among the parameters
  # above. The pool's id is random; its tags aren't.
  statement {
    sid       = "SignInTestUsers"
    effect    = "Allow"
    actions   = ["cognito-idp:AdminInitiateAuth"]
    resources = ["arn:aws:cognito-idp:${local.account_arn_part}:userpool/*"]

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/Project"
      values   = [var.project]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/Environment"
      values   = [var.environment]
    }
  }

  statement {
    sid       = "InvokeFunctions"
    effect    = "Allow"
    actions   = ["lambda:InvokeFunction"]
    resources = [local.project_function_arns]
  }

  # Evals and cloud tests work as the settlement agent (#176), and run a branch's search
  # code as the deployed search function (#173). Both roles trust this one, and neither
  # can reach a Claim.
  statement {
    sid     = "BecomeEvalRoles"
    effect  = "Allow"
    actions = ["sts:AssumeRole"]
    resources = [
      "arn:aws:iam::${var.aws_account_id}:role/${local.name_prefix}-claims-handling-agent",
      "arn:aws:iam::${var.aws_account_id}:role/${local.name_prefix}-claims-handling-search-policy",
    ]
  }

  statement {
    sid       = "StartStateMachines"
    effect    = "Allow"
    actions   = ["states:StartExecution", "states:StartSyncExecution"]
    resources = ["arn:aws:states:${local.account_arn_part}:stateMachine:${local.name_prefix}-*"]
  }

  # The review's cloud test finds the run of its own Claim (#113).
  statement {
    sid       = "ListExecutions"
    effect    = "Allow"
    actions   = ["states:ListExecutions"]
    resources = ["arn:aws:states:${local.account_arn_part}:stateMachine:${local.name_prefix}-*"]
  }

  statement {
    sid    = "WatchExecutions"
    effect = "Allow"
    actions = [
      "states:DescribeExecution",
      "states:GetExecutionHistory",
      "states:StopExecution",
    ]
    resources = ["arn:aws:states:${local.account_arn_part}:execution:${local.name_prefix}-*:*"]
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
    resources = ["arn:aws:s3:::${local.name_prefix}-*/test-runs/*"]
  }

  # The pipeline's cloud test looks for personal details in a Redacted Copy (#115).
  # Never the uploads or the extraction output, which are full of them.
  statement {
    sid       = "ReadRedactedCopies"
    effect    = "Allow"
    actions   = ["s3:GetObject"]
    resources = ["arn:aws:s3:::${local.name_prefix}-claims-intake-*/redacted/*"]
  }

  # A cloud test finds a request's trace by its claim_id (#170). Only what a search
  # returns, never a whole trace.
  statement {
    sid     = "FindTraces"
    effect  = "Allow"
    actions = ["xray:GetTraceSummaries"]
    # xray:GetTraceSummaries supports no resource-level permissions.
    resources = ["*"]
  }

  # Bedrock judges what the Policy search suite found (#173). It may call Nova Pro, and nothing dearer.
  statement {
    sid       = "StartJudge"
    effect    = "Allow"
    actions   = ["bedrock:CreateEvaluationJob"]
    resources = ["arn:aws:bedrock:${var.region}::foundation-model/amazon.nova-pro-v1:0"]
  }

  # Its jobs' ids are random.
  statement {
    sid       = "WatchJudge"
    effect    = "Allow"
    actions   = ["bedrock:GetEvaluationJob", "bedrock:StopEvaluationJob"]
    resources = ["arn:aws:bedrock:${local.account_arn_part}:evaluation-job/*"]
  }

  statement {
    sid       = "PassJudgeRole"
    effect    = "Allow"
    actions   = ["iam:PassRole"]
    resources = ["arn:aws:iam::${var.aws_account_id}:role/${local.name_prefix}-claims-handling-evaluation"]

    condition {
      test     = "StringEquals"
      variable = "iam:PassedToService"
      values   = ["bedrock.amazonaws.com"]
    }
  }

  # The leaked-data sweeper lists test-runs/ only.
  statement {
    sid       = "TestDataList"
    effect    = "Allow"
    actions   = ["s3:ListBucket"]
    resources = ["arn:aws:s3:::${local.name_prefix}-*"]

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
