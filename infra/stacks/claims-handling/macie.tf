# What Macie looks for in the intake bucket, and which of its findings reach a person
# (#105, #120). The foundation stack turns Macie on.

# Two letters and eight digits, as in the domain's policy_number.py. Macie uses it only
# where it is named: `//infra:macie:configure` puts it in the daily discovery.
resource "aws_macie2_custom_data_identifier" "policy_number" {
  name        = "${local.name_prefix}-policy-number"
  description = "A flood policy number, such as FL10000001"
  regex       = "[A-Z]{2}\\d{8}"
}

locals {
  # The originals under claims/ and the extraction output hold personal data on purpose,
  # so a finding there is no news. A redacted copy's key holds ids only.
  macie_findings = {
    redacted-copy = {
      category = "CLASSIFICATION"
      object   = { s3Object = { key = [{ prefix = local.intake_prefixes.redacted }] } }
      paths    = { key = "$.detail.resourcesAffected.s3Object.key" }
      text     = "Personal data may still be in a redacted copy. Macie finding: <type>. Severity: <severity>. Object: <key>. What to do: DEVS.md, When an alarm arrives."
    }
    intake-bucket = {
      category = "POLICY"
      object   = {}
      paths    = {}
      text     = "The intake bucket may have become less private. Macie finding: <type>. Severity: <severity>. What to do: DEVS.md, When an alarm arrives."
    }
  }
}

resource "aws_cloudwatch_event_rule" "macie_finding" {
  for_each = local.macie_findings

  name        = "${local.name_prefix}-${each.key}-finding"
  description = "Macie found something a person must look at"
  event_pattern = jsonencode({
    source      = ["aws.macie"]
    detail-type = ["Macie Finding"]
    detail = {
      category          = [each.value.category]
      resourcesAffected = merge({ s3Bucket = { name = [aws_s3_bucket.intake.bucket] } }, each.value.object)
    }
  })
}

# The event also has the account id, IP addresses and who did it: none of it is sent.
# The text is one quoted JSON string, which is what an email gets.
resource "aws_cloudwatch_event_target" "macie_finding" {
  for_each = local.macie_findings

  rule     = aws_cloudwatch_event_rule.macie_finding[each.key].name
  arn      = module.foundation.ops_alarm_topic_arn
  role_arn = aws_iam_role.macie_finding.arn

  input_transformer {
    input_paths = merge({
      type     = "$.detail.type"
      severity = "$.detail.severity.description"
    }, each.value.paths)
    input_template = "\"${each.value.text}\""
  }
}

# A role, not a statement in the topic's policy: AWS supports no condition there for
# EventBridge, nor in the key's policy, so any rule in any account could publish.
resource "aws_iam_role" "macie_finding" {
  name               = "${local.name_prefix}-macie-finding"
  description        = "Emails the operator about a Macie finding"
  assume_role_policy = data.aws_iam_policy_document.macie_finding_assume.json
}

data "aws_iam_policy_document" "macie_finding_assume" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["events.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [var.aws_account_id]
    }
  }
}

data "aws_iam_policy_document" "macie_finding" {
  statement {
    sid       = "Publish"
    effect    = "Allow"
    actions   = ["sns:Publish"]
    resources = [module.foundation.ops_alarm_topic_arn]
  }

  # The topic is encrypted with a key of the bootstrap stack, whose id isn't published.
  # Through SNS only, and the statement above names the one topic the role can reach.
  statement {
    sid       = "EncryptForTheTopic"
    effect    = "Allow"
    actions   = ["kms:Decrypt", "kms:GenerateDataKey*"]
    resources = ["arn:aws:kms:${var.region}:${var.aws_account_id}:key/*"]

    condition {
      test     = "StringEquals"
      variable = "kms:ViaService"
      values   = ["sns.${var.region}.amazonaws.com"]
    }
  }
}

resource "aws_iam_role_policy" "macie_finding" {
  name   = "email-findings"
  role   = aws_iam_role.macie_finding.name
  policy = data.aws_iam_policy_document.macie_finding.json
}
