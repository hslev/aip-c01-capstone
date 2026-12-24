# The Claims Handling API (#100): one Lambda behind an API Gateway REST API, served
# to browsers at /api/* on the site's own origin (the web stack's CloudFront).

module "api" {
  source = "../../modules/python-lambda"

  name    = "${local.name_prefix}-api"
  handler = "claims_handling_api.handler.handler"
  artifact = {
    filename = var.api_zip
    # try(): tflint evaluates the default path without the zip being built.
    source_code_hash = try(filebase64sha256(var.api_zip), "")
  }
  policy_json = data.aws_iam_policy_document.api.json
  environment_variables = merge(local.database_environment, {
    CLAIMS_HANDLING_IDEMPOTENCY_TABLE = aws_dynamodb_table.idempotency.name
    CLAIMS_HANDLING_INTAKE_BUCKET     = aws_s3_bucket.intake.bucket
    # Nothing reads it. Naming the invocation here makes this function wait for the
    # migrations; `depends_on` would hide the module's IAM policies from the plan.
    CLAIMS_HANDLING_MIGRATIONS = aws_lambda_invocation.migrate.triggers["migrations"]
  })

  # Below the gateway's 29 s, so the function answers for itself. The memory buys
  # CPU: importing the framework is most of a cold start.
  settings = { timeout = 28, memory_size = 1024 }
}

data "aws_iam_policy_document" "api" {
  source_policy_documents = [data.aws_iam_policy_document.database_access.json]

  statement {
    sid    = "RememberIdempotencyKeys"
    effect = "Allow"
    actions = [
      "dynamodb:DeleteItem",
      "dynamodb:GetItem",
      "dynamodb:PutItem",
      "dynamodb:UpdateItem",
    ]
    resources = [aws_dynamodb_table.idempotency.arn]
  }

  # An upload grant is signed with this role, so it can do no more than the role can.
  statement {
    sid       = "GrantUploads"
    effect    = "Allow"
    actions   = ["s3:PutObject"]
    resources = ["${aws_s3_bucket.intake.arn}/claims/*"]
  }

  # The same goes for the link to a Claim's document, which always names a version.
  statement {
    sid       = "LinkToDocuments"
    effect    = "Allow"
    actions   = ["s3:GetObjectVersion"]
    resources = ["${aws_s3_bucket.intake.arn}/claims/*"]
  }

  # A submitted Review ends the run that waited for it, and so does another document,
  # which fails it with a Conflict.
  statement {
    sid       = "SignalReviews"
    effect    = "Allow"
    actions   = ["states:SendTaskSuccess", "states:SendTaskFailure"]
    resources = [local.state_machine_arn]
  }
}

# What an Idempotency-Key created, for 24 hours. Hashes and ids only,
# and losing it loses no Claim, so it has no backups and no prevent_destroy.
resource "aws_dynamodb_table" "idempotency" {
  name         = "${local.name_prefix}-idempotency"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "id"

  attribute {
    name = "id"
    type = "S"
  }

  ttl {
    attribute_name = "expiration"
    enabled        = true
  }
}
