# Where the stacks' CloudWatch alarms go: an email to the owner (#105). A topic of its
# own, because any message to budget-alarm fires the kill switch (cost_guard.tf).
# Macie's findings come here too (#120), but through a role that claims-handling gives
# its EventBridge rules, so EventBridge itself needs no place in these policies.

resource "aws_sns_topic" "ops_alarm" {
  name              = "${local.name_prefix}-ops-alarm"
  kms_master_key_id = aws_kms_key.alerts.arn
}

# Nothing arrives until the owner has clicked the link in AWS's confirmation email.
resource "aws_sns_topic_subscription" "ops_alarm_owner" {
  topic_arn = aws_sns_topic.ops_alarm.arn
  protocol  = "email"
  endpoint  = var.budget_alert_email
}

resource "aws_sns_topic_policy" "ops_alarm" {
  arn    = aws_sns_topic.ops_alarm.arn
  policy = data.aws_iam_policy_document.ops_alarm_topic.json
}

data "aws_iam_policy_document" "ops_alarm_topic" {
  statement {
    sid       = "AlarmsPublish"
    effect    = "Allow"
    actions   = ["SNS:Publish"]
    resources = [aws_sns_topic.ops_alarm.arn]

    principals {
      type        = "Service"
      identifiers = ["cloudwatch.amazonaws.com"]
    }

    condition {
      test     = "ArnLike"
      variable = "aws:SourceArn"
      values   = ["arn:aws:cloudwatch:${local.account_arn_part}:alarm:${local.name_prefix}-*"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [var.aws_account_id]
    }
  }
}
