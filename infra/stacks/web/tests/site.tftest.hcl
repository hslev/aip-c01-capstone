# Offline: every run plans against a mocked AWS provider, so no credentials
# and no AWS calls are needed.

mock_provider "aws" {
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{}" }
  }
  mock_resource "aws_cloudfront_distribution" {
    defaults = {
      arn         = "arn:aws:cloudfront::123456789012:distribution/EMOCK"
      domain_name = "dmock.cloudfront.net"
    }
  }
  mock_resource "aws_cloudfront_function" {
    defaults = { arn = "arn:aws:cloudfront::123456789012:function/mock" }
  }
}

# What the foundation stack would publish.
override_module {
  target = module.foundation
  outputs = {
    user_pool_id      = "us-east-1_mockpool"
    web_client_id     = "mock-web-client"
    machine_client_id = "mock-machine-client"
    auth_domain       = "auth.example.com"
    issuer            = "https://cognito-idp.us-east-1.amazonaws.com/us-east-1_mockpool"
  }
}

# Inputs: tests/terraform.tfvars (shared by every test file).

run "the_bucket_is_private" {
  command = plan

  assert {
    condition = alltrue([
      aws_s3_bucket_public_access_block.site.block_public_acls,
      aws_s3_bucket_public_access_block.site.block_public_policy,
      aws_s3_bucket_public_access_block.site.ignore_public_acls,
      aws_s3_bucket_public_access_block.site.restrict_public_buckets,
    ])
    error_message = "All four Block Public Access settings must be on."
  }

  assert {
    condition     = one(aws_s3_bucket_ownership_controls.site.rule).object_ownership == "BucketOwnerEnforced"
    error_message = "ACLs must be disabled (BucketOwnerEnforced)."
  }
}

# CloudFront signs for every AWS customer, so the service principal alone would
# let anyone's distribution read the bucket.
run "only_this_distribution_reads_the_bucket" {
  command = plan

  assert {
    condition = alltrue([
      for s in data.aws_iam_policy_document.site_bucket.statement :
      s.effect == "Deny" || (
        s.actions == toset(["s3:GetObject"])
        && one(s.principals).type == "Service"
        && one(s.principals).identifiers == toset(["cloudfront.amazonaws.com"])
        && anytrue([
          for c in s.condition :
          c.test == "StringEquals" && c.variable == "AWS:SourceArn"
          && c.values == tolist([aws_cloudfront_distribution.site.arn])
        ])
      )
    ])
    error_message = "The only grant must be s3:GetObject to this stack's distribution."
  }

  assert {
    condition = anytrue([
      for s in data.aws_iam_policy_document.site_bucket.statement :
      s.effect == "Deny" && s.actions == toset(["s3:*"]) && anytrue([
        for c in s.condition :
        c.test == "Bool" && c.variable == "aws:SecureTransport" && c.values == tolist(["false"])
      ])
    ])
    error_message = "The bucket policy must deny every request without TLS."
  }

  assert {
    condition = (
      aws_cloudfront_origin_access_control.site.signing_behavior == "always"
      && aws_cloudfront_origin_access_control.site.signing_protocol == "sigv4"
    )
    error_message = "CloudFront must sign every request to the bucket."
  }
}

run "browsers_are_moved_to_https" {
  command = plan

  assert {
    condition     = one(aws_cloudfront_distribution.site.default_cache_behavior).viewer_protocol_policy == "redirect-to-https"
    error_message = "HTTP must be redirected to HTTPS: the session cookies are Secure."
  }

  assert {
    condition     = one(one(aws_cloudfront_response_headers_policy.site.security_headers_config).strict_transport_security).access_control_max_age_sec >= 31536000
    error_message = "Strict-Transport-Security must last at least a year."
  }
}

# A custom error response covers the whole distribution, so it would also turn
# the API's 403 and 404 answers into the app shell.
run "app_routes_are_rewritten_on_the_sites_own_behaviour" {
  command = plan

  assert {
    condition     = length(aws_cloudfront_distribution.site.custom_error_response) == 0
    error_message = "The distribution must have no custom error response."
  }

  assert {
    condition = anytrue([
      for f in one(aws_cloudfront_distribution.site.default_cache_behavior).function_association :
      f.event_type == "viewer-request" && f.function_arn == aws_cloudfront_function.spa_rewrite.arn
    ])
    error_message = "The site's behaviour must run the SPA rewrite on viewer requests."
  }

  assert {
    condition     = aws_cloudfront_function.spa_rewrite.publish
    error_message = "An unpublished function would leave the rewrite in development only."
  }
}

# The policy the browser journeys run under, with this environment's origins.
run "the_site_is_served_under_the_production_csp" {
  command = plan

  assert {
    condition = one(one(aws_cloudfront_response_headers_policy.site.security_headers_config).content_security_policy).content_security_policy == join("; ", [
      "default-src 'none'",
      "script-src 'self'",
      "style-src 'self'",
      "img-src 'self'",
      "font-src 'self'",
      "connect-src 'self' https://auth.example.com https://cognito-idp.us-east-1.amazonaws.com",
      "manifest-src 'self'",
      "base-uri 'none'",
      "form-action 'self'",
      "frame-ancestors 'none'",
      "object-src 'none'",
    ])
    error_message = "The CSP must be security-headers.json with only the two Cognito origins added."
  }
}

run "the_other_security_headers_are_served_too" {
  command = plan

  assert {
    condition = (
      length(one(aws_cloudfront_response_headers_policy.site.security_headers_config).content_type_options) == 1
      && one(one(aws_cloudfront_response_headers_policy.site.security_headers_config).frame_options).frame_option == "DENY"
      && one(one(aws_cloudfront_response_headers_policy.site.security_headers_config).referrer_policy).referrer_policy == "strict-origin-when-cross-origin"
    )
    error_message = "nosniff, frame denial and the referrer policy must be served."
  }

  assert {
    condition = toset([
      for h in one(aws_cloudfront_response_headers_policy.site.custom_headers_config).items : h.header
    ]) == toset(["Cross-Origin-Opener-Policy", "Permissions-Policy"])
    error_message = "Every header CloudFront has no setting for must be served as a custom header."
  }

  assert {
    condition     = one(aws_cloudfront_distribution.site.default_cache_behavior).response_headers_policy_id == aws_cloudfront_response_headers_policy.site.id
    error_message = "The site's behaviour must use the headers policy."
  }
}

run "the_app_gets_this_environments_config" {
  command = plan

  assert {
    condition = jsondecode(aws_s3_object.config.content) == {
      environment = "dev"
      apiUrl      = "https://dmock.cloudfront.net/api"
      cognito = {
        userPoolId       = "us-east-1_mockpool"
        userPoolClientId = "mock-web-client"
        domain           = "auth.example.com"
      }
    }
    error_message = "config.json must match the schema in frontend/web/src/shared/config/config.ts."
  }

  assert {
    condition     = aws_s3_object.config.cache_control == "no-cache"
    error_message = "A cached config.json would keep browsers on old values after an apply."
  }
}
