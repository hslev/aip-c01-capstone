# CloudWatch Transaction Search: X-Ray writes every span it receives to the log group
# aws/spans. AgentCore needs it for its own traces (ADR 0002). It is one setting per
# account and AWS Region, and it moves the traces of every Lambda, so it lives here.
#
# Taking the destination or the indexing rule out of this file changes nothing in AWS,
# because neither can be deleted. To go back, set `destination = "XRay"`.

data "aws_iam_policy_document" "spans_delivery" {
  statement {
    sid     = "TransactionSearchXRayAccess"
    effect  = "Allow"
    actions = ["logs:PutLogEvents"]
    # The two groups AWS documents. The second stays empty: Application Signals is off.
    resources = [
      "arn:aws:logs:${var.region}:${var.aws_account_id}:log-group:aws/spans:*",
      "arn:aws:logs:${var.region}:${var.aws_account_id}:log-group:/aws/application-signals/data:*",
    ]

    principals {
      type        = "Service"
      identifiers = ["xray.amazonaws.com"]
    }

    condition {
      test     = "ArnLike"
      variable = "aws:SourceArn"
      values   = ["arn:aws:xray:${var.region}:${var.aws_account_id}:*"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [var.aws_account_id]
    }
  }
}

resource "aws_cloudwatch_log_resource_policy" "spans_delivery" {
  policy_name     = "${local.name_prefix}-spans-delivery"
  policy_document = data.aws_iam_policy_document.spans_delivery.json
}

resource "aws_xray_trace_segment_destination" "this" {
  destination = "CloudWatchLogs"

  # X-Ray refuses the destination while it can't write there.
  depends_on = [aws_cloudwatch_log_resource_policy.spans_delivery]
}

# `Default` is the account's only rule, and it always exists. X-Ray finds a trace by its
# claim_id only if the trace is indexed.
resource "aws_xray_indexing_rule" "default" {
  name = "Default"

  rule {
    probabilistic {
      desired_sampling_percentage = 100
    }
  }

  depends_on = [aws_xray_trace_segment_destination.this]
}

# AWS makes aws/spans when the destination changes, and refuses that name to anyone else.
# So the group can only be imported once it is there: the first apply turns Transaction
# Search on, and the next one sets the retention (DEVS.md, "Transaction Search").
# No depends_on, or the list would be unknown until apply and the plan would fail.
data "aws_cloudwatch_log_groups" "spans" {
  log_group_name_prefix = "aws/spans"
}

locals {
  spans_log_groups = toset([for name in data.aws_cloudwatch_log_groups.spans.log_group_names : name if name == "aws/spans"])
}

import {
  for_each = local.spans_log_groups
  to       = aws_cloudwatch_log_group.spans[each.key]
  id       = each.key
}

resource "aws_cloudwatch_log_group" "spans" {
  for_each = local.spans_log_groups

  name              = each.key
  retention_in_days = 30
  # Deleting it would lose every trace. Taking it out of this file only forgets it.
  skip_destroy = true
}
