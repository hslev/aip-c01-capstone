# The lake bucket. raw/ is the archive: every refresh of a source file, exactly
# as published. iceberg/ holds the tables' own files, which Athena manages.
# OpenTofu owns the bucket; the admin CLI owns every table in it, in SQL (#102).

#trivy:ignore:AVD-AWS-0132 -- FEMA's public data; keys are AWS-managed unless a decision needs otherwise (expires 2027-12-31)
resource "aws_s3_bucket" "lake" {
  bucket = local.bucket_names.lake

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_versioning" "lake" {
  bucket = aws_s3_bucket.lake.id

  versioning_configuration {
    status = "Enabled"
  }
}

# Nothing under raw/ ever expires: FEMA doesn't keep old refreshes. A rebuilt
# table leaves its old files behind as noncurrent versions; a week is enough to
# notice a bad load.
resource "aws_s3_bucket_lifecycle_configuration" "lake" {
  bucket = aws_s3_bucket.lake.id

  rule {
    id     = "expire-replaced-table-files"
    status = "Enabled"

    filter {
      prefix = "iceberg/"
    }

    noncurrent_version_expiration {
      noncurrent_days = 7
    }

    expiration {
      expired_object_delete_marker = true
    }
  }

  rule {
    id     = "abort-incomplete-uploads"
    status = "Enabled"
    filter {}

    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }

  # S3 rejects a noncurrent-version rule until versioning is on.
  depends_on = [aws_s3_bucket_versioning.lake]
}

data "aws_iam_policy_document" "lake" {
  statement {
    sid       = "DenyInsecureTransport"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.lake.arn, "${aws_s3_bucket.lake.arn}/*"]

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

  # Raw snapshots are never deleted, by anyone. Lifting this takes a reviewed
  # change to this policy.
  statement {
    sid       = "DenyRawDelete"
    effect    = "Deny"
    actions   = ["s3:DeleteObject", "s3:DeleteObjectVersion"]
    resources = ["${aws_s3_bucket.lake.arn}/raw/*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }
  }

  # ... and never replaced: a write must carry If-None-Match, which S3 refuses
  # when the object exists. It also rules out multipart uploads, whose ETag isn't
  # the file's MD5; the CLI checks that MD5.
  statement {
    sid       = "DenyRawOverwrite"
    effect    = "Deny"
    actions   = ["s3:PutObject"]
    resources = ["${aws_s3_bucket.lake.arn}/raw/*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    condition {
      test     = "Null"
      variable = "s3:if-none-match"
      values   = ["true"]
    }
  }
}

resource "aws_s3_bucket_policy" "lake" {
  bucket = aws_s3_bucket.lake.id
  policy = data.aws_iam_policy_document.lake.json

  # A bucket policy is public-policy-checked; apply it after BPA is on.
  depends_on = [aws_s3_bucket_public_access_block.lake]
}
