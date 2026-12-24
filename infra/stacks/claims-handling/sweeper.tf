# The sweeper: once a day it deletes the Claims that `cloud` tests left behind, and at
# the start of an Eval Run every Claim of `evals-adjuster`. Which
# users count as test users, and how old a Claim must be, is fixed in its code
# (SweepTestClaims), not here: a wrong setting would delete a real Adjuster's work.

module "sweeper" {
  source = "../../modules/python-lambda"

  name    = "${local.name_prefix}-sweeper"
  handler = "claims_handling_pipeline.sweeper.handler"
  artifact = {
    filename = var.pipeline_zip
    # try(): tflint evaluates the default path without the zip being built.
    source_code_hash = try(filebase64sha256(var.pipeline_zip), "")
  }
  policy_json           = data.aws_iam_policy_document.sweeper.json
  environment_variables = local.step_environment

  # A paused cluster has to wake first; the function itself gives up after 3 min.
  # The memory is for the tracing layer.
  settings = { timeout = 300, memory_size = 512 }
}

data "aws_iam_policy_document" "sweeper" {
  source_policy_documents = [data.aws_iam_policy_document.database_access.json]

  statement {
    sid       = "FindClaimFiles"
    effect    = "Allow"
    actions   = ["s3:ListBucketVersions"]
    resources = [aws_s3_bucket.intake.arn]
  }

  statement {
    sid       = "DeleteClaimFiles"
    effect    = "Allow"
    actions   = ["s3:DeleteObject", "s3:DeleteObjectVersion"]
    resources = [for prefix in ["claims", "extraction", "redacted"] : "${aws_s3_bucket.intake.arn}/${prefix}/*"]
  }

  # A run that waits for the Review of a deleted Claim would wait for a year.
  statement {
    sid       = "StopWaitingRuns"
    effect    = "Allow"
    actions   = ["states:StopExecution"]
    resources = ["arn:aws:states:${var.region}:${var.aws_account_id}:execution:${local.state_machine_name}:*"]
  }

  statement {
    sid       = "FindTestUsers"
    effect    = "Allow"
    actions   = ["cognito-idp:AdminGetUser"]
    resources = ["arn:aws:cognito-idp:${var.region}:${var.aws_account_id}:userpool/${module.foundation.user_pool_id}"]
  }
}

# A failed run is tried twice more by Lambda, and the next day's run catches up.
resource "aws_cloudwatch_event_rule" "daily_sweep" {
  name                = "${local.name_prefix}-daily-sweep"
  description         = "Starts the sweeper at night in the US"
  schedule_expression = "cron(0 7 * * ? *)"
}

resource "aws_cloudwatch_event_target" "sweeper" {
  rule = aws_cloudwatch_event_rule.daily_sweep.name
  arn  = module.sweeper.function_arn
}

resource "aws_lambda_permission" "daily_sweep" {
  statement_id   = "DailySweep"
  action         = "lambda:InvokeFunction"
  function_name  = module.sweeper.function_name
  principal      = "events.amazonaws.com"
  source_arn     = aws_cloudwatch_event_rule.daily_sweep.arn
  source_account = var.aws_account_id
}
