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

# What the claims-handling stack would publish.
override_module {
  target = module.claims_handling
  outputs = {
    api_domain    = "mock.execute-api.us-east-1.amazonaws.com"
    api_stage     = "api"
    socket_domain = "mocklive.execute-api.us-east-1.amazonaws.com"
    socket_stage  = "ws"
    upload_origin = "https://mock-intake.s3.us-east-1.amazonaws.com"
  }
}

# What the dev-tools stack would publish.
override_module {
  target = module.dev_tools
  outputs = {
    api_domain = "mockdevtools.execute-api.us-east-1.amazonaws.com"
    api_stage  = "dev-tools"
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

# A custom error page covers the whole distribution, so it would also turn the
# API's 403 and 404 answers into the app shell.
run "app_routes_are_rewritten_on_the_sites_own_behaviour" {
  command = plan

  assert {
    condition     = alltrue([for r in aws_cloudfront_distribution.site.custom_error_response : try(length(r.response_page_path), 0) == 0])
    error_message = "The distribution must have no custom error page."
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
      "connect-src 'self' https://auth.example.com https://cognito-idp.us-east-1.amazonaws.com https://mock-intake.s3.us-east-1.amazonaws.com",
      "manifest-src 'self'",
      "base-uri 'none'",
      "form-action 'self'",
      "frame-ancestors 'none'",
      "object-src 'none'",
    ])
    error_message = "The CSP must be security-headers.json with only the two Cognito origins and the intake bucket added."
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
      liveUrl     = "wss://dmock.cloudfront.net/ws"
      devToolsUrl = "https://dmock.cloudfront.net/dev-tools"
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

# Anyone can read these without signing in. The intake bucket was once named after the
# account, and the CSP names that bucket.
run "a_header_that_holds_the_account_id_is_refused" {
  command = plan

  override_module {
    target = module.claims_handling
    outputs = {
      api_domain    = "mock.execute-api.us-east-1.amazonaws.com"
      api_stage     = "api"
      socket_domain = "mocklive.execute-api.us-east-1.amazonaws.com"
      socket_stage  = "ws"
      upload_origin = "https://intake-123456789012.s3.us-east-1.amazonaws.com"
    }
  }

  expect_failures = [aws_cloudfront_response_headers_policy.site]
}

run "a_config_that_holds_the_account_id_is_refused" {
  command = plan

  override_module {
    target = module.claims_handling
    outputs = {
      api_domain    = "mock.execute-api.us-east-1.amazonaws.com"
      api_stage     = "api-123456789012"
      socket_domain = "mocklive.execute-api.us-east-1.amazonaws.com"
      socket_stage  = "ws"
      upload_origin = "https://mock-intake.s3.us-east-1.amazonaws.com"
    }
  }

  expect_failures = [aws_s3_object.config]
}

run "the_api_is_served_from_the_sites_origin" {
  command = plan

  assert {
    condition = (
      aws_cloudfront_distribution.site.ordered_cache_behavior[0].path_pattern == "/api/*"
      && aws_cloudfront_distribution.site.ordered_cache_behavior[0].target_origin_id == "claims-api"
      && contains([
        for o in aws_cloudfront_distribution.site.origin :
        "${o.origin_id} ${o.domain_name}"
      ], "claims-api mock.execute-api.us-east-1.amazonaws.com")
    )
    error_message = "/api/* must go to the Claims Handling API."
  }

  assert {
    condition     = length(aws_cloudfront_distribution.site.ordered_cache_behavior[0].function_association) == 0
    error_message = "The API's paths must not be rewritten to the app shell."
  }
}

# One Adjuster's answer must never be served to another.
run "nothing_of_the_api_is_cached" {
  command = plan

  assert {
    condition = (
      aws_cloudfront_distribution.site.ordered_cache_behavior[0].cache_policy_id == data.aws_cloudfront_cache_policy.caching_disabled.id
      && data.aws_cloudfront_cache_policy.caching_disabled.name == "Managed-CachingDisabled"
    )
    error_message = "The API's behaviour must not cache."
  }
}

# A passing error of S3 must not outlast itself in the site's cache.
run "no_error_is_cached" {
  command = plan

  assert {
    condition = length(setsubtract([403, 404, 500, 502, 503, 504], [
      for r in aws_cloudfront_distribution.site.custom_error_response : r.error_code if r.error_caching_min_ttl == 0
    ])) == 0
    error_message = "CloudFront must not keep an origin's error for its default 10 seconds."
  }
}

run "the_api_gets_the_token_but_no_cookies" {
  command = plan

  assert {
    condition = (
      one(aws_cloudfront_origin_request_policy.api.headers_config).header_behavior == "allExcept"
      && one(one(aws_cloudfront_origin_request_policy.api.headers_config).headers).items == toset(["Host"])
      && one(aws_cloudfront_origin_request_policy.api.cookies_config).cookie_behavior == "none"
    )
    error_message = "The Authorization header must reach the API; the session cookies must not."
  }
}

run "the_websocket_is_served_from_the_sites_origin" {
  command = plan

  assert {
    condition = (
      aws_cloudfront_distribution.site.ordered_cache_behavior[1].path_pattern == "/ws"
      && aws_cloudfront_distribution.site.ordered_cache_behavior[1].target_origin_id == "claims-live"
      && contains([
        for o in aws_cloudfront_distribution.site.origin :
        "${o.origin_id} ${o.domain_name}"
      ], "claims-live mocklive.execute-api.us-east-1.amazonaws.com")
    )
    error_message = "/ws must go to the WebSocket API, whose stage has that name."
  }

  assert {
    condition = (
      aws_cloudfront_distribution.site.ordered_cache_behavior[1].viewer_protocol_policy == "https-only"
      && aws_cloudfront_distribution.site.ordered_cache_behavior[1].origin_request_policy_id == aws_cloudfront_origin_request_policy.api.id
      && aws_cloudfront_distribution.site.ordered_cache_behavior[1].cache_policy_id == data.aws_cloudfront_cache_policy.caching_disabled.id
    )
    error_message = "The handshake needs the viewer's Sec-WebSocket headers, one of which holds the token, and TLS all the way."
  }

  assert {
    condition     = length(aws_cloudfront_distribution.site.logging_config) == 0
    error_message = "With logging on, somebody has to check first that no log can hold the handshake's headers."
  }
}

run "the_dev_tools_are_served_from_the_sites_origin" {
  command = plan

  assert {
    condition = (
      aws_cloudfront_distribution.site.ordered_cache_behavior[2].path_pattern == "/dev-tools/*"
      && aws_cloudfront_distribution.site.ordered_cache_behavior[2].target_origin_id == "dev-tools"
      && contains([
        for o in aws_cloudfront_distribution.site.origin :
        "${o.origin_id} ${o.domain_name}"
      ], "dev-tools mockdevtools.execute-api.us-east-1.amazonaws.com")
    )
    error_message = "/dev-tools/* must go to the dev-tools stack's API, whose stage has that name."
  }

  # The answer is another user's token.
  assert {
    condition = (
      aws_cloudfront_distribution.site.ordered_cache_behavior[2].cache_policy_id == data.aws_cloudfront_cache_policy.caching_disabled.id
      && aws_cloudfront_distribution.site.ordered_cache_behavior[2].viewer_protocol_policy == "https-only"
      && aws_cloudfront_distribution.site.ordered_cache_behavior[2].origin_request_policy_id == aws_cloudfront_origin_request_policy.api.id
      && contains(aws_cloudfront_distribution.site.ordered_cache_behavior[2].allowed_methods, "POST")
    )
    error_message = "A token must travel over TLS and never be cached, and the developer's own must reach the gateway."
  }
}
