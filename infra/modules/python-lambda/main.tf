# A Python Lambda from a prebuilt zip (#37): its own role (caller's scoped
# policy + log writing), its own log group, python3.14 on arm64 (the build
# task targets aarch64-manylinux, #55).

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

  environment {
    variables = var.environment_variables
  }

  logging_config {
    log_format = "JSON"
    log_group  = aws_cloudwatch_log_group.this.name
  }

  # Rights first, so the first invocation can already log.
  depends_on = [aws_iam_role_policy.function, aws_iam_role_policy.logs]
}
