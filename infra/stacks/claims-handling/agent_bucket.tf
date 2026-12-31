# The agent bucket: what the settlement agent is made of, by the start of the key. So far
# the Policy's passages, which the ingestion function writes, and what an Eval Run leaves
# under test-runs/. No Policyholder's data.

resource "aws_s3_bucket" "agent" {
  bucket = "${local.name_prefix}-agent-${var.aws_account_id}"

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_public_access_block" "agent" {
  bucket = aws_s3_bucket.agent.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "agent" {
  bucket = aws_s3_bucket.agent.id

  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

#trivy:ignore:AWS-0132 -- encrypted with S3's own key; a customer-managed one costs money (expires 2027-12-31)
resource "aws_s3_bucket_server_side_encryption_configuration" "agent" {
  bucket = aws_s3_bucket.agent.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_versioning" "agent" {
  bucket = aws_s3_bucket.agent.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "agent" {
  bucket = aws_s3_bucket.agent.id

  rule {
    id     = "old-passages"
    status = "Enabled"
    filter {
      prefix = local.passages_prefix
    }
    noncurrent_version_expiration {
      noncurrent_days = 30
    }
  }

  # An Eval Run's own folder keeps what matters.
  rule {
    id     = "eval-runs"
    status = "Enabled"
    filter {
      prefix = local.eval_runs_prefix
    }
    expiration {
      days = 30
    }
    noncurrent_version_expiration {
      noncurrent_days = 1
    }
  }

  rule {
    id     = "broken-uploads"
    status = "Enabled"
    filter {}
    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
  depends_on = [aws_s3_bucket_versioning.agent]
}

data "aws_iam_policy_document" "agent_bucket" {
  statement {
    sid       = "OnlyOverTls"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.agent.arn, "${aws_s3_bucket.agent.arn}/*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }
    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_s3_bucket_policy" "agent" {
  bucket = aws_s3_bucket.agent.id
  policy = data.aws_iam_policy_document.agent_bucket.json

  depends_on = [aws_s3_bucket_public_access_block.agent]
}
