# From an uploaded object to a run of the pipeline: S3 tells EventBridge, and one rule
# starts the state machine. An event that can't be delivered lands in a queue.

locals {
  # Put together by hand for the roles of its own steps: the state machine needs their
  # functions first, so asking it for its ARN would be a cycle.
  state_machine_name = "${local.name_prefix}-proof-of-loss"
  state_machine_arn  = "arn:aws:states:${var.region}:${var.aws_account_id}:stateMachine:${local.state_machine_name}"
}

resource "aws_sfn_state_machine" "proof_of_loss" {
  name     = local.state_machine_name
  type     = "STANDARD"
  role_arn = aws_iam_role.state_machine.arn
  definition = templatefile("${path.module}/state_machines/proof-of-loss.asl.json", {
    for name, step in module.step : "${name}_arn" => step.function_arn
  })

  # Never the data: a name typed into a file could be in it one day.
  logging_configuration {
    level                  = "ERROR"
    include_execution_data = false
    log_destination        = "${aws_cloudwatch_log_group.state_machine.arn}:*"
  }

  # A run is one trace: its own steps, then what each function did (ADR 0002).
  tracing_configuration {
    enabled = true
  }

  depends_on = [aws_iam_role_policy.state_machine]
}

# The prefix is one AWS's own log policy covers, so it never grows with each new group.
resource "aws_cloudwatch_log_group" "state_machine" {
  name              = "/aws/vendedlogs/states/${local.name_prefix}-proof-of-loss"
  retention_in_days = 30
}

data "aws_iam_policy_document" "state_machine_assume" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["states.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [var.aws_account_id]
    }
  }
}

resource "aws_iam_role" "state_machine" {
  name               = "${local.name_prefix}-proof-of-loss"
  description        = "Runs the steps of the Proof of Loss pipeline"
  assume_role_policy = data.aws_iam_policy_document.state_machine_assume.json
}

data "aws_iam_policy_document" "state_machine" {
  statement {
    sid       = "RunSteps"
    effect    = "Allow"
    actions   = ["lambda:InvokeFunction"]
    resources = [for step in module.step : step.function_arn]
  }

  # Log delivery has no resource-level rights; AWS documents exactly these with "*".
  statement {
    sid    = "DeliverLogs"
    effect = "Allow"
    actions = [
      "logs:CreateLogDelivery",
      "logs:DeleteLogDelivery",
      "logs:DescribeLogGroups",
      "logs:DescribeResourcePolicies",
      "logs:GetLogDelivery",
      "logs:ListLogDeliveries",
      "logs:PutResourcePolicy",
      "logs:UpdateLogDelivery",
    ]
    resources = ["*"]
  }

  # X-Ray supports no resource-level permissions for any of these.
  statement {
    sid    = "WriteTraces"
    effect = "Allow"
    actions = [
      "xray:GetSamplingRules",
      "xray:GetSamplingTargets",
      "xray:PutTelemetryRecords",
      "xray:PutTraceSegments",
    ]
    resources = ["*"]
  }
}

resource "aws_iam_role_policy" "state_machine" {
  name   = "run-steps"
  role   = aws_iam_role.state_machine.name
  policy = data.aws_iam_policy_document.state_machine.json
}

# Under claims/ only: BDA writes to the same bucket, and its output must not start a run.
resource "aws_cloudwatch_event_rule" "document_uploaded" {
  name        = "${local.name_prefix}-document-uploaded"
  description = "A Proof of Loss landed in the intake bucket"
  event_pattern = jsonencode({
    source        = ["aws.s3"]
    "detail-type" = ["Object Created"]
    detail = {
      bucket = { name = [aws_s3_bucket.intake.bucket] }
      object = { key = [{ prefix = local.intake_prefixes.uploads }] }
    }
  })
}

resource "aws_cloudwatch_event_target" "proof_of_loss" {
  rule     = aws_cloudwatch_event_rule.document_uploaded.name
  arn      = aws_sfn_state_machine.proof_of_loss.arn
  role_arn = aws_iam_role.document_uploaded.arn

  input_transformer {
    input_paths = {
      key        = "$.detail.object.key"
      version_id = "$.detail.object.version-id"
      etag       = "$.detail.object.etag"
    }
    input_template = <<-JSON
      {"key": <key>, "version_id": <version_id>, "etag": <etag>}
    JSON
  }

  dead_letter_config {
    arn = aws_sqs_queue.undelivered_uploads.arn
  }
}

data "aws_iam_policy_document" "document_uploaded_assume" {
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

resource "aws_iam_role" "document_uploaded" {
  name               = "${local.name_prefix}-document-uploaded"
  description        = "Starts the Proof of Loss pipeline for an uploaded document"
  assume_role_policy = data.aws_iam_policy_document.document_uploaded_assume.json
}

data "aws_iam_policy_document" "document_uploaded" {
  statement {
    sid       = "StartRuns"
    effect    = "Allow"
    actions   = ["states:StartExecution"]
    resources = [aws_sfn_state_machine.proof_of_loss.arn]
  }
}

resource "aws_iam_role_policy" "document_uploaded" {
  name   = "start-runs"
  role   = aws_iam_role.document_uploaded.name
  policy = data.aws_iam_policy_document.document_uploaded.json
}

# Events hold object keys, so ids. Two weeks to notice, then send them again.
resource "aws_sqs_queue" "undelivered_uploads" {
  name                      = "${local.name_prefix}-undelivered-uploads"
  message_retention_seconds = 1209600
  sqs_managed_sse_enabled   = true
}

data "aws_iam_policy_document" "undelivered_uploads" {
  statement {
    sid       = "OnlyThisRule"
    effect    = "Allow"
    actions   = ["sqs:SendMessage"]
    resources = [aws_sqs_queue.undelivered_uploads.arn]

    principals {
      type        = "Service"
      identifiers = ["events.amazonaws.com"]
    }
    condition {
      test     = "ArnEquals"
      variable = "aws:SourceArn"
      values   = [aws_cloudwatch_event_rule.document_uploaded.arn]
    }
  }
}

resource "aws_sqs_queue_policy" "undelivered_uploads" {
  queue_url = aws_sqs_queue.undelivered_uploads.url
  policy    = data.aws_iam_policy_document.undelivered_uploads.json
}
