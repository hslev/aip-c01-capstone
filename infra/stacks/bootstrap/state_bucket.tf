# Remote state for every stack. Must match the backend block in versions.tf.

resource "aws_kms_key" "state" {
  description             = "Encrypts OpenTofu state in ${local.state_bucket_name}"
  enable_key_rotation     = true
  deletion_window_in_days = 30

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_kms_alias" "state" {
  name          = "alias/${local.name_prefix}-tfstate"
  target_key_id = aws_kms_key.state.key_id
}

resource "aws_s3_bucket" "state" {
  bucket = local.state_bucket_name

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_versioning" "state" {
  bucket = aws_s3_bucket.state.id

  versioning_configuration {
    status = "Enabled"
  }
}

# Versioning keeps every state write, and every plan's .tflock put + delete
# (use_lockfile) leaves a version and a delete marker, so without a rule they
# pile up forever (#65). 90 days covers noticing a bad apply and rolling back
# to an older state version; the 10 newest noncurrent versions are kept however
# old, so a stack that is rarely applied never loses its whole history.
resource "aws_s3_bucket_lifecycle_configuration" "state" {
  bucket = aws_s3_bucket.state.id

  rule {
    id     = "expire-old-state-versions"
    status = "Enabled"
    filter {}

    noncurrent_version_expiration {
      noncurrent_days           = 90
      newer_noncurrent_versions = 10
    }

    # A released lock leaves a delete marker; drop it once no versions remain.
    expiration {
      expired_object_delete_marker = true
    }

    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }

  # S3 rejects a noncurrent-version rule until versioning is on.
  depends_on = [aws_s3_bucket_versioning.state]
}

resource "aws_s3_bucket_server_side_encryption_configuration" "state" {
  bucket = aws_s3_bucket.state.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm     = "aws:kms"
      kms_master_key_id = aws_kms_key.state.arn
    }
    bucket_key_enabled = true
  }
}

resource "aws_s3_bucket_public_access_block" "state" {
  bucket = aws_s3_bucket.state.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "state" {
  bucket = aws_s3_bucket.state.id

  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

data "aws_iam_policy_document" "state_bucket" {
  statement {
    sid       = "DenyInsecureTransport"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.state.arn, "${aws_s3_bucket.state.arn}/*"]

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

  # Story 61: only the owner's SSO role and the CI roles that run tofu reach
  # state. Root stays as break-glass if the SSO name is wrong. ARN strings
  # (not role references) so the policy survives a role being recreated.
  statement {
    sid       = "DenyAllButStateUsers"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.state.arn, "${aws_s3_bucket.state.arn}/*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    condition {
      test     = "ArnNotLike"
      variable = "aws:PrincipalArn"
      values = [
        "arn:aws:iam::${var.aws_account_id}:root",
        # With or without the region segment Identity Center adds to the path.
        "arn:aws:iam::${var.aws_account_id}:role/aws-reserved/sso.amazonaws.com/*AWSReservedSSO_${var.sso_permission_set_name}_*",
        "arn:aws:iam::${var.aws_account_id}:role/${local.ci_roles.plan.name}",
        "arn:aws:iam::${var.aws_account_id}:role/${local.ci_roles.apply.name}",
      ]
    }
  }
}

resource "aws_s3_bucket_policy" "state" {
  bucket = aws_s3_bucket.state.id
  policy = data.aws_iam_policy_document.state_bucket.json

  # A bucket policy is public-policy-checked; apply it after BPA is on.
  depends_on = [aws_s3_bucket_public_access_block.state]
}
