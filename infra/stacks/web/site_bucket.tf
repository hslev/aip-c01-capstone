# The built web app. Nothing here is data: `mise run //infra:web:publish`
# uploads it again from source, so the bucket has no prevent_destroy or versions.

resource "aws_s3_bucket" "site" {
  bucket = "${local.name_prefix}-web-site-${var.aws_account_id}"
}

#trivy:ignore:AWS-0132 -- the site's files are public, and a customer-managed key costs money for nothing (expires 2027-12-31)
resource "aws_s3_bucket_server_side_encryption_configuration" "site" {
  bucket = aws_s3_bucket.site.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "site" {
  bucket = aws_s3_bucket.site.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "site" {
  bucket = aws_s3_bucket.site.id

  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

data "aws_iam_policy_document" "site_bucket" {
  statement {
    sid       = "DenyInsecureTransport"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.site.arn, "${aws_s3_bucket.site.arn}/*"]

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

  statement {
    sid       = "AllowThisDistribution"
    effect    = "Allow"
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.site.arn}/*"]

    principals {
      type        = "Service"
      identifiers = ["cloudfront.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "AWS:SourceArn"
      values   = [aws_cloudfront_distribution.site.arn]
    }
  }
}

resource "aws_s3_bucket_policy" "site" {
  bucket = aws_s3_bucket.site.id
  policy = data.aws_iam_policy_document.site_bucket.json

  # A bucket policy is public-policy-checked; apply it after BPA is on.
  depends_on = [aws_s3_bucket_public_access_block.site]
}

# The app's runtime config, so one build serves every environment. Its schema:
# frontend/web/src/shared/config/config.ts.
resource "aws_s3_object" "config" {
  bucket        = aws_s3_bucket.site.id
  key           = "config.json"
  content_type  = "application/json"
  cache_control = "no-cache"

  content = jsonencode({
    environment = var.environment
    # Same origin as the site, so the API needs no CORS (cdn.tf).
    apiUrl = "${local.site_url}/${module.claims_handling.api_stage}"
    cognito = {
      userPoolId       = module.foundation.user_pool_id
      userPoolClientId = module.foundation.web_client_id
      domain           = module.foundation.auth_domain
    }
  })
}
