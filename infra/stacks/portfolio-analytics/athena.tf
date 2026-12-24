# Where queries run, and the databases they see. The tables are the CLI's.

resource "aws_athena_workgroup" "portfolio" {
  name        = "portfolio"
  description = "Queries over the Portfolio; caps what each one may scan."

  configuration {
    # The caller can't pick another result location or drop the encryption.
    enforce_workgroup_configuration = true
    # 1 GB. The whole NFIP file is 108 MB, so only a runaway query hits it.
    bytes_scanned_cutoff_per_query     = 1073741824
    publish_cloudwatch_metrics_enabled = true

    engine_version {
      selected_engine_version = "Athena engine version 3"
    }

    result_configuration {
      output_location       = "s3://${aws_s3_bucket.athena_results.bucket}/results/"
      expected_bucket_owner = var.aws_account_id

      encryption_configuration {
        encryption_option = "SSE_S3"
      }
    }
  }
}

resource "aws_glue_catalog_database" "portfolio_raw" {
  name        = "portfolio_raw"
  description = "Source files as published, one external table each. Read by loads, not by people."
}

resource "aws_glue_catalog_database" "portfolio" {
  name        = "portfolio"
  description = "The Portfolio: Loss Records to analyse, as Iceberg tables."
}

# Query results: copies of data that lives elsewhere, so they expire and the
# bucket isn't protected or versioned.
#trivy:ignore:AVD-AWS-0132 -- FEMA's public data; keys are AWS-managed unless a decision needs otherwise (expires 2027-12-31)
resource "aws_s3_bucket" "athena_results" {
  bucket = local.bucket_names.athena_results
}

resource "aws_s3_bucket_lifecycle_configuration" "athena_results" {
  bucket = aws_s3_bucket.athena_results.id

  rule {
    id     = "expire-results"
    status = "Enabled"
    filter {}

    expiration {
      days = 7
    }

    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}

data "aws_iam_policy_document" "athena_results" {
  statement {
    sid       = "DenyInsecureTransport"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.athena_results.arn, "${aws_s3_bucket.athena_results.arn}/*"]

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

resource "aws_s3_bucket_policy" "athena_results" {
  bucket = aws_s3_bucket.athena_results.id
  policy = data.aws_iam_policy_document.athena_results.json

  depends_on = [aws_s3_bucket_public_access_block.athena_results]
}
