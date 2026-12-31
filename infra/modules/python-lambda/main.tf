# A Python Lambda from a prebuilt zip (#37): its own role (caller's scoped
# policy + log writing), its own log group, python3.14 on arm64 (the build
# task targets aarch64-manylinux, #55), traced through the OpenTelemetry layer (#105).

locals {
  # AWS's own layer, v0.24.0, the same for x86 and arm64. The version is pinned: a new
  # one can write new attributes, so read what its spans hold before moving it.
  tracing_layer_arn = "arn:aws:lambda:us-east-1:615299751070:layer:AWSOpenTelemetryDistroPython:35"

  tracing_environment = {
    AWS_LAMBDA_EXEC_WRAPPER = "/opt/otel-instrument"
    # Traces only. The layer picks AWS's own exporter just when Application Signals is
    # on, so without it both names below have to be given.
    OTEL_AWS_APPLICATION_SIGNALS_ENABLED = "false"
    OTEL_PYTHON_DISTRO                   = "aws_distro"
    OTEL_PYTHON_CONFIGURATOR             = "aws_configurator"
    # Emptied before a span leaves the function: real paths, query strings, exception
    # texts and the access key's id. The route's template stays.
    AWS_REDACT_SPAN_ATTRIBUTES = join(",", [
      "http.target",
      "http.url",
      "http.user_agent",
      "url.*",
      "exception.message",
      "exception.stacktrace",
      "aws.auth.account.access_key",
    ])
  }
}

resource "aws_cloudwatch_log_group" "this" {
  name = "/aws/lambda/${var.name}"
  # 30 days is a project rule (#42), not a per-function setting.
  retention_in_days = 30
}

data "aws_iam_policy_document" "assume" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }

  # IAM takes no pattern as a principal, so the account is named and the condition
  # picks the roles. Each of them also needs the right to assume this one.
  dynamic "statement" {
    for_each = length(var.assumable_by) == 0 ? [] : [var.assumable_by]

    content {
      sid     = "RunItsCodeElsewhere"
      effect  = "Allow"
      actions = ["sts:AssumeRole"]

      principals {
        type        = "AWS"
        identifiers = distinct([for arn in statement.value : join(":", [join(":", slice(split(":", arn), 0, 5)), "root"])])
      }
      condition {
        test     = "ArnLike"
        variable = "aws:PrincipalArn"
        values   = statement.value
      }
    }
  }
}

resource "aws_iam_role" "this" {
  name               = var.name
  description        = "Execution role of the ${var.name} Lambda"
  assume_role_policy = data.aws_iam_policy_document.assume.json
}

resource "aws_iam_role_policy" "function" {
  name   = "function"
  role   = aws_iam_role.this.name
  policy = var.policy_json
}

data "aws_iam_policy_document" "logs" {
  # The log group exists already, so no logs:CreateLogGroup.
  statement {
    effect    = "Allow"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.this.arn}:*"]
  }
}

resource "aws_iam_role_policy" "logs" {
  name   = "logs"
  role   = aws_iam_role.this.name
  policy = data.aws_iam_policy_document.logs.json
}

data "aws_iam_policy_document" "tracing" {
  statement {
    effect  = "Allow"
    actions = ["xray:PutTelemetryRecords", "xray:PutTraceSegments"]
    # Neither action supports resource-level permissions.
    resources = ["*"]
  }
}

resource "aws_iam_role_policy" "tracing" {
  name   = "tracing"
  role   = aws_iam_role.this.name
  policy = data.aws_iam_policy_document.tracing.json

  lifecycle {
    enabled = var.tracing
  }
}

resource "aws_lambda_function" "this" {
  function_name    = var.name
  role             = aws_iam_role.this.arn
  package_type     = "Zip"
  filename         = var.artifact.filename
  source_code_hash = var.artifact.source_code_hash
  handler          = var.handler
  runtime          = "python3.14"
  architectures    = ["arm64"]
  timeout          = var.settings.timeout
  memory_size      = var.settings.memory_size
  layers           = var.tracing ? [local.tracing_layer_arn] : []

  environment {
    # The module's come last: no caller can switch the redaction off.
    variables = merge(var.environment_variables, var.tracing ? local.tracing_environment : {})
  }

  tracing_config {
    mode = var.tracing ? "Active" : "PassThrough"
  }

  logging_config {
    log_format = "JSON"
    log_group  = aws_cloudwatch_log_group.this.name
  }

  # Rights first: the first invocation must be able to log, and Lambda refuses active
  # tracing to a role that can't write traces.
  depends_on = [aws_iam_role_policy.function, aws_iam_role_policy.logs, aws_iam_role_policy.tracing]
}
