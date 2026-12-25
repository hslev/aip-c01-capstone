# The intake bucket: what Adjusters upload under claims/, and what Bedrock Data
# Automation read from it under extraction/. Both hold a Policyholder's personal data.

# The site's CSP names this bucket to everyone, so its name must not hold the account id.
# The provider adds a random suffix once and keeps it in the state. A prefix may have 37
# characters at most, which is why this one is shorter than local.name_prefix.
resource "aws_s3_bucket" "intake" {
  bucket_prefix = "${var.project}-${var.environment}-claims-intake-"

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_public_access_block" "intake" {
  bucket = aws_s3_bucket.intake.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "intake" {
  bucket = aws_s3_bucket.intake.id

  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

#trivy:ignore:AWS-0132 -- encrypted with S3's own key; a customer-managed one costs money (expires 2027-12-31)
resource "aws_s3_bucket_server_side_encryption_configuration" "intake" {
  bucket = aws_s3_bucket.intake.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# A pipeline run checks the version its event named, and the review shows that one, also
# after a second upload to the key. Bedrock Data Automation can only be given the key, so
# a run whose version isn't the newest any more never starts it.
resource "aws_s3_bucket_versioning" "intake" {
  bucket = aws_s3_bucket.intake.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "intake" {
  bucket = aws_s3_bucket.intake.id

  # Nothing current expires, the extraction output included: BDA is paid by the page,
  # so a document is read once. A deleted Claim takes all its files with it.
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
  depends_on = [aws_s3_bucket_versioning.intake]
}

# The browser uploads straight to the bucket. Any origin: the site's own is known only
# to the web stack, which comes later, and a grant is the only thing that lets anyone in.
resource "aws_s3_bucket_cors_configuration" "intake" {
  bucket = aws_s3_bucket.intake.id

  cors_rule {
    allowed_methods = ["GET", "POST"]
    allowed_origins = ["*"]
    allowed_headers = ["*"]
    max_age_seconds = 3000
  }
}

resource "aws_s3_bucket_notification" "intake" {
  bucket      = aws_s3_bucket.intake.id
  eventbridge = true
}

data "aws_iam_policy_document" "intake_bucket" {
  statement {
    sid       = "OnlyOverTls"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.intake.arn, "${aws_s3_bucket.intake.arn}/*"]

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

resource "aws_s3_bucket_policy" "intake" {
  bucket = aws_s3_bucket.intake.id
  policy = data.aws_iam_policy_document.intake_bucket.json

  depends_on = [aws_s3_bucket_public_access_block.intake]
}
