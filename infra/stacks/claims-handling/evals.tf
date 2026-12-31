# What the Policy search suite needs of this stack (#173): the judge's role, and where to
# find it all. Who may run evals is local.eval_role_arns.

locals {
  judge_model_arn = "arn:aws:bedrock:${var.region}::foundation-model/amazon.nova-pro-v1:0"
  # The CI test role may write under it, in every bucket of the project.
  eval_runs_prefix = "test-runs/"
}

data "aws_iam_policy_document" "evaluation_assume" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["bedrock.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [var.aws_account_id]
    }
    condition {
      test     = "ArnLike"
      variable = "aws:SourceArn"
      values   = ["arn:aws:bedrock:${var.region}:${var.aws_account_id}:evaluation-job/*"]
    }
  }
}

resource "aws_iam_role" "evaluation" {
  name               = "${local.name_prefix}-evaluation"
  description        = "What Bedrock may use to judge an Eval Run"
  assume_role_policy = data.aws_iam_policy_document.evaluation_assume.json
}

data "aws_iam_policy_document" "evaluation" {
  statement {
    sid    = "KeepEvalRuns"
    effect = "Allow"
    actions = [
      "s3:AbortMultipartUpload",
      "s3:GetObject",
      "s3:PutObject",
    ]
    resources = ["${aws_s3_bucket.agent.arn}/${local.eval_runs_prefix}*"]
  }

  statement {
    sid    = "FindEvalRuns"
    effect = "Allow"
    actions = [
      "s3:GetBucketLocation",
      "s3:ListBucket",
      "s3:ListBucketMultipartUploads",
    ]
    resources = [aws_s3_bucket.agent.arn]
  }

  statement {
    sid       = "CallJudge"
    effect    = "Allow"
    actions   = ["bedrock:InvokeModel"]
    resources = [local.judge_model_arn]
  }
}

resource "aws_iam_role_policy" "evaluation" {
  name   = "evaluation"
  role   = aws_iam_role.evaluation.name
  policy = data.aws_iam_policy_document.evaluation.json
}

resource "aws_ssm_parameter" "policy_search_evals" {
  name = "/${var.project}/${var.environment}/claims-handling/policy-search-evals"
  type = "String"
  # insecure_value: no secret among them, so plans show it.
  insecure_value = jsonencode({
    search_role_arn    = module.search_policy.role_arn
    search_environment = local.policy_index_environment
    judge_role_arn     = aws_iam_role.evaluation.arn
    bucket             = aws_s3_bucket.agent.bucket
  })
}
