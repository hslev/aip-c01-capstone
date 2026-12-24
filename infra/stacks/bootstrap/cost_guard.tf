# The kill switch (#37): budget at 100 % actual -> SNS (budget.tf) -> cost-guard,
# which attaches the managed deny-all policy below to every role tagged
# Project=<project>, except the deploy roles and itself, and then pauses Macie
# (#120), which bills by the day under no role of ours. Code:
# backend/tooling/cost-guard (#55). The only way back: the manual reset,
# `mise run //infra:cost-guard:reset`.

locals {
  cost_guard_name = "${local.name_prefix}-cost-guard"

  # cost-guard tags every role it denies with this key (value "true"), so a
  # person sees why it stopped; the apply role is denied changing the tag
  # (ci_policies.tf).
  cost_guard_denied_tag = "CostGuardDenied"
  all_role_arns         = "arn:aws:iam::${var.aws_account_id}:role/*"

  # #63: one managed policy, so IAM conditions (iam:PolicyARN) can name it.
  # The ARN is built, not read from the resource, so the policies that name it
  # are known at plan time and the IAM gate (#61) checks them on the first plan.
  cost_guard_deny_policy_name = "${local.name_prefix}-cost-guard-deny-all"
  cost_guard_deny_policy_arn  = "arn:aws:iam::${var.aws_account_id}:policy/${local.cost_guard_deny_policy_name}"

  # The bootstrap deploy roles keep working so the stack can still be fixed;
  # the guard keeps working so it can reset. The test-runner deploys nothing
  # and runs paid workloads, so it is denied like any other project role.
  cost_guard_excluded_roles = [
    aws_iam_role.ci["plan"].name,
    aws_iam_role.ci["apply"].name,
    local.cost_guard_name,
  ]
}

# An explicit Deny on everything overrides every Allow the role has.
data "aws_iam_policy_document" "cost_guard_deny_all" {
  statement {
    sid       = "CostGuardDenyAll"
    effect    = "Deny"
    actions   = ["*"]
    resources = ["*"]
  }
}

resource "aws_iam_policy" "cost_guard_deny_all" {
  name        = local.cost_guard_deny_policy_name
  description = "cost-guard kill switch: denies everything to the roles it is attached to"
  policy      = data.aws_iam_policy_document.cost_guard_deny_all.json

  # The ARN is built from locals, so nothing else orders this after the apply
  # role's own policy, which grants iam:CreatePolicy on it.
  depends_on = [aws_iam_role_policy.ci]
}

data "aws_iam_policy_document" "cost_guard" {
  statement {
    sid     = "FindProjectRoles"
    effect  = "Allow"
    actions = ["iam:ListRoles"]
    # iam:ListRoles supports no resource-level permissions.
    resources = ["*"]
  }

  # Every role in the account: a role is matched by its Project tag, not its
  # name, so later stacks' roles may be named anything. ListRolePolicies finds
  # the legacy inline deny on reset, which the guard may no longer delete.
  statement {
    sid       = "ReadRoles"
    effect    = "Allow"
    actions   = ["iam:ListRolePolicies", "iam:ListRoleTags"]
    resources = [local.all_role_arns]
  }

  # Changes land only on roles carrying the project tag, and the only policy
  # the guard may attach or detach is the deny: a hijacked guard can deny
  # project roles, never grant them anything.
  statement {
    sid       = "DenyOrReleaseProjectRoles"
    effect    = "Allow"
    actions   = ["iam:AttachRolePolicy", "iam:DetachRolePolicy"]
    resources = [local.all_role_arns]

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/Project"
      values   = [var.project]
    }

    condition {
      test     = "ArnEquals"
      variable = "iam:PolicyARN"
      values   = [local.cost_guard_deny_policy_arn]
    }
  }

  statement {
    sid       = "MarkProjectRoles"
    effect    = "Allow"
    actions   = ["iam:TagRole", "iam:UntagRole"]
    resources = [local.all_role_arns]

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/Project"
      values   = [var.project]
    }
  }

  # Not DisableMacie, which deletes the findings and the settings.
  statement {
    sid     = "PauseAndResumeMacie"
    effect  = "Allow"
    actions = ["macie2:UpdateMacieSession"]
    # macie2:UpdateMacieSession supports no resource-level permissions.
    resources = ["*"]
  }
}

module "cost_guard" {
  source = "../../modules/python-lambda"

  name    = local.cost_guard_name
  handler = "cost_guard.entrypoints.handler.handler"
  artifact = {
    filename = var.cost_guard_zip
    # try(): tflint evaluates the default path without the zip being built.
    # A real plan never gets here without it: the variable validation fails first.
    source_code_hash = try(filebase64sha256(var.cost_guard_zip), "")
  }
  policy_json = data.aws_iam_policy_document.cost_guard.json

  environment_variables = {
    COST_GUARD_PROJECT = var.project
    # A JSON array: IAM role names may contain commas.
    COST_GUARD_EXCLUDED_ROLES  = jsonencode(local.cost_guard_excluded_roles)
    COST_GUARD_DENIED_TAG_KEY  = local.cost_guard_denied_tag
    COST_GUARD_DENY_POLICY_ARN = local.cost_guard_deny_policy_arn
  }

  # Botocore times out at 3 s connect / 10 s read with 3 attempts (#55). Macie comes
  # last and gets 2 attempts of at most 7 s.
  settings = { timeout = 60 }

  # The kill switch must start whatever happens to a layer.
  tracing = false
}

resource "aws_sns_topic_subscription" "cost_guard" {
  topic_arn = aws_sns_topic.budget_alarm.arn
  protocol  = "lambda"
  endpoint  = module.cost_guard.function_arn
}

resource "aws_lambda_permission" "cost_guard_from_budget_alarm" {
  statement_id  = "BudgetAlarmTopic"
  action        = "lambda:InvokeFunction"
  function_name = module.cost_guard.function_name
  principal     = "sns.amazonaws.com"
  source_arn    = aws_sns_topic.budget_alarm.arn
}
