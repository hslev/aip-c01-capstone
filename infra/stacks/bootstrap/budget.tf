# Spending cap (#37). AWS has no native hard cap and budget data lags by hours,
# so this is a near-cap: emails at 50 % / 80 % actual and 100 % forecast, and at
# 100 % actual the SNS topic below triggers the cost-guard kill switch
# (cost_guard.tf). Not a Budget Action: that needs the role names up front, and
# the roles come from later stacks.

locals {
  budget_email_alerts = {
    actual_50      = { type = "ACTUAL", threshold = 50 }
    actual_80      = { type = "ACTUAL", threshold = 80 }
    forecasted_100 = { type = "FORECASTED", threshold = 100 }
  }
}

resource "aws_budgets_budget" "monthly" {
  name         = "${local.name_prefix}-monthly"
  budget_type  = "COST"
  limit_amount = "30"
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  # Usage before credits: AWS subtracts credits and refunds by default, so a
  # month they cover would read $0 and never alert or fire the kill switch.
  cost_types {
    include_credit = false
    include_refund = false
  }

  dynamic "notification" {
    for_each = local.budget_email_alerts

    content {
      notification_type          = notification.value.type
      threshold                  = notification.value.threshold
      threshold_type             = "PERCENTAGE"
      comparison_operator        = "GREATER_THAN"
      subscriber_email_addresses = [var.budget_alert_email]
    }
  }

  # The kill switch. Also emailed, so the owner knows why everything stopped.
  notification {
    notification_type          = "ACTUAL"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    comparison_operator        = "GREATER_THAN"
    subscriber_email_addresses = [var.budget_alert_email]
    subscriber_sns_topic_arns  = [aws_sns_topic.budget_alarm.arn]
  }
}

# Customer managed: AWS Budgets can't publish to a topic encrypted with the
# AWS managed aws/sns key (its key policy can't grant budgets.amazonaws.com),
# and trivy fails unencrypted topics. ~$1/month. The ops-alarm topic uses it too.
resource "aws_kms_key" "alerts" {
  description             = "Encrypts the ${local.name_prefix} alarm topics"
  enable_key_rotation     = true
  deletion_window_in_days = 30
  policy                  = data.aws_iam_policy_document.alerts_key.json
}

resource "aws_kms_alias" "alerts" {
  name          = "alias/${local.name_prefix}-alerts"
  target_key_id = aws_kms_key.alerts.key_id
}

data "aws_iam_policy_document" "alerts_key" {
  # The default key policy: IAM policies in this account decide who else may
  # use the key. A key policy's resource is always the key itself ("*").
  statement {
    sid       = "AccountIamPolicies"
    effect    = "Allow"
    actions   = ["kms:*"]
    resources = ["*"]

    principals {
      type        = "AWS"
      identifiers = ["arn:aws:iam::${var.aws_account_id}:root"]
    }
  }

  statement {
    sid       = "BudgetsPublish"
    effect    = "Allow"
    actions   = ["kms:Decrypt", "kms:GenerateDataKey"]
    resources = ["*"]

    principals {
      type        = "Service"
      identifiers = ["budgets.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [var.aws_account_id]
    }
  }

  # Only to encrypt for ops-alarm: the policy of budget-alarm lets no alarm publish.
  statement {
    sid       = "AlarmsPublish"
    effect    = "Allow"
    actions   = ["kms:Decrypt", "kms:GenerateDataKey*"]
    resources = ["*"]

    principals {
      type        = "Service"
      identifiers = ["cloudwatch.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [var.aws_account_id]
    }
  }
}

resource "aws_sns_topic" "budget_alarm" {
  name              = "${local.name_prefix}-budget-alarm"
  kms_master_key_id = aws_kms_key.alerts.arn
}

resource "aws_sns_topic_policy" "budget_alarm" {
  arn    = aws_sns_topic.budget_alarm.arn
  policy = data.aws_iam_policy_document.budget_alarm_topic.json
}

data "aws_iam_policy_document" "budget_alarm_topic" {
  statement {
    sid       = "BudgetsPublish"
    effect    = "Allow"
    actions   = ["SNS:Publish"]
    resources = [aws_sns_topic.budget_alarm.arn]

    principals {
      type        = "Service"
      identifiers = ["budgets.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [var.aws_account_id]
    }
  }
}

# Spikes the budget can't see yet (it lags), per service, emailed daily. AWS
# creates one per-service monitor (Default-Services-Monitor) in every account
# and allows no second one, so this subscribes to that monitor (#57).
resource "aws_ce_anomaly_subscription" "owner" {
  name             = "${local.name_prefix}-owner"
  frequency        = "DAILY"
  monitor_arn_list = [var.anomaly_monitor_arn]

  subscriber {
    type    = "EMAIL"
    address = var.budget_alert_email
  }

  # Only anomalies with >= $5 total impact: less is noise on a $30 budget.
  threshold_expression {
    dimension {
      key           = "ANOMALY_TOTAL_IMPACT_ABSOLUTE"
      match_options = ["GREATER_THAN_OR_EQUAL"]
      values        = ["5"]
    }
  }
}
