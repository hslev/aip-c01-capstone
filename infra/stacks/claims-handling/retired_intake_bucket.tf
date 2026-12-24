# The bucket whose name holds the account id, kept until every document in it is gone (#110).

resource "aws_s3_bucket" "retired_intake" {
  bucket = "${local.name_prefix}-intake-${var.aws_account_id}"

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_public_access_block" "retired_intake" {
  bucket = aws_s3_bucket.retired_intake.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "retired_intake" {
  bucket = aws_s3_bucket.retired_intake.id

  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

#trivy:ignore:AWS-0132 -- encrypted with S3's own key; a customer-managed one costs money (expires 2027-12-31)
resource "aws_s3_bucket_server_side_encryption_configuration" "retired_intake" {
  bucket = aws_s3_bucket.retired_intake.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# A pipeline run reads the version its event named, also after a second upload.
resource "aws_s3_bucket_versioning" "retired_intake" {
  bucket = aws_s3_bucket.retired_intake.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "retired_intake" {
  bucket = aws_s3_bucket.retired_intake.id

  # The fields are in the database by then, and BDA can write them again.
  rule {
    id     = "expire-extraction-output"
    status = "Enabled"
    filter {
      prefix = "extraction/"
    }
    expiration {
      days = 30
    }
  }

  rule {
    id     = "clean-up"
    status = "Enabled"
    filter {}
    noncurrent_version_expiration {
      noncurrent_days = 30
    }
    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
  depends_on = [aws_s3_bucket_versioning.retired_intake]
}

# The browser uploads straight to the bucket. Any origin: the site's own is known only
# to the web stack, which comes later, and a grant is the only thing that lets anyone in.
resource "aws_s3_bucket_cors_configuration" "retired_intake" {
  bucket = aws_s3_bucket.retired_intake.id

  cors_rule {
    allowed_methods = ["GET", "POST"]
    allowed_origins = ["*"]
    allowed_headers = ["*"]
    max_age_seconds = 3000
  }
}

resource "aws_s3_bucket_notification" "retired_intake" {
  bucket      = aws_s3_bucket.retired_intake.id
  eventbridge = true
}

data "aws_iam_policy_document" "retired_intake_bucket" {
  statement {
    sid       = "OnlyOverTls"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.retired_intake.arn, "${aws_s3_bucket.retired_intake.arn}/*"]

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

resource "aws_s3_bucket_policy" "retired_intake" {
  bucket = aws_s3_bucket.retired_intake.id
  policy = data.aws_iam_policy_document.retired_intake_bucket.json

  depends_on = [aws_s3_bucket_public_access_block.retired_intake]
}
