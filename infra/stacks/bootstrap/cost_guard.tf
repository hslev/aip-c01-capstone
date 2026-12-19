# The kill switch (#37): budget at 100 % actual -> SNS (budget.tf) -> cost-guard,
# which attaches a deny-all inline policy to every role tagged
# Project=<project>, except the deploy roles and itself. Code:
# backend/tooling/cost-guard (#55). The only way back: the manual reset,
# `mise run //infra:cost-guard:reset`.

locals {
  cost_guard_name = "${local.name_prefix}-cost-guard"

  # cost-guard tags every role it denies with this key (value "true") and the
  # apply role is denied touching such a role's inline policies or the tag
  # (ci_policies.tf). IAM has no condition key for an inline policy's name.
  cost_guard_denied_tag = "CostGuardDenied"
  all_role_arns         = "arn:aws:iam::${var.aws_account_id}:role/*"

  # The bootstrap deploy roles keep working so the stack can still be fixed;
  # the guard keeps working so it can reset. The test-runner deploys nothing
  # and runs paid workloads, so it is denied like any other project role.
  cost_guard_excluded_roles = [
    aws_iam_role.ci["plan"].name,
    aws_iam_role.ci["apply"].name,
    local.cost_guard_name,
  ]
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
  # name, so later stacks' roles may be named anything.
  statement {
    sid       = "ReadRoleTags"
    effect    = "Allow"
    actions   = ["iam:ListRoleTags"]
    resources = [local.all_role_arns]
  }

  # Changes land only on roles carrying the project tag.
  statement {
    sid    = "DenyOrReleaseProjectRoles"
    effect = "Allow"
    actions = [
      "iam:DeleteRolePolicy",
      "iam:PutRolePolicy",
      "iam:TagRole",
      "iam:UntagRole",
    ]
    resources = [local.all_role_arns]

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/Project"
      values   = [var.project]
    }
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
    COST_GUARD_EXCLUDED_ROLES = jsonencode(local.cost_guard_excluded_roles)
    COST_GUARD_DENIED_TAG_KEY = local.cost_guard_denied_tag
  }

  # Botocore times out at 3 s connect / 10 s read with 3 attempts (#55).
  settings = { timeout = 60 }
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
