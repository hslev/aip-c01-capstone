# CloudFront in front of the private site bucket: the only way in.

resource "aws_cloudfront_origin_access_control" "site" {
  name                              = "${local.name_prefix}-web-site"
  description                       = "Signs CloudFront's requests to the site bucket"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

resource "aws_cloudfront_function" "spa_rewrite" {
  name    = "${local.name_prefix}-spa-rewrite"
  comment = "Serves the app shell for app routes"
  runtime = "cloudfront-js-2.0"
  publish = true
  code    = file("${local.frontend}/edge/spa-rewrite.js")
}

resource "aws_cloudfront_response_headers_policy" "site" {
  name    = "${local.name_prefix}-web-site"
  comment = "The web app's CSP and security headers"

  security_headers_config {
    content_security_policy {
      content_security_policy = local.security_headers["Content-Security-Policy"]
      override                = true
    }
    content_type_options {
      override = true
    }
    frame_options {
      frame_option = local.security_headers["X-Frame-Options"]
      override     = true
    }
    referrer_policy {
      referrer_policy = local.security_headers["Referrer-Policy"]
      override        = true
    }
    # Only here, not in security-headers.json: the local preview is plain HTTP.
    strict_transport_security {
      access_control_max_age_sec = 31536000
      include_subdomains         = true
      override                   = true
    }
  }

  custom_headers_config {
    dynamic "items" {
      for_each = { for name, value in local.security_headers : name => value if !contains(local.dedicated_headers, name) }

      content {
        header   = items.key
        value    = items.value
        override = true
      }
    }
  }

  # Checked on the real values, because they come from other stacks.
  lifecycle {
    precondition {
      condition     = !strcontains(jsonencode(local.security_headers), var.aws_account_id)
      error_message = "A security header would show the account id to everyone; look for a resource named after it."
    }
  }
}

data "aws_cloudfront_cache_policy" "caching_optimized" {
  name = "Managed-CachingOptimized"
}

data "aws_cloudfront_cache_policy" "caching_disabled" {
  name = "Managed-CachingDisabled"
}

# Everything but the Host, which API Gateway routes by, and the cookies: sign-in
# keeps its tokens there, and the API needs only the Authorization header.
resource "aws_cloudfront_origin_request_policy" "api" {
  name    = "${local.name_prefix}-api"
  comment = "What the API gets of a viewer's request"

  cookies_config {
    cookie_behavior = "none"
  }
  headers_config {
    header_behavior = "allExcept"
    headers {
      items = ["Host"]
    }
  }
  query_strings_config {
    query_string_behavior = "all"
  }
}

#trivy:ignore:AWS-0011 -- a WAF web ACL costs more per month than the rest of the site, and it serves only public files (expires 2027-12-31)
resource "aws_cloudfront_distribution" "site" {
  comment             = "${local.name_prefix} web app"
  enabled             = true
  is_ipv6_enabled     = true
  http_version        = "http2and3"
  default_root_object = "index.html"
  # North America and Europe only: the cheapest class.
  price_class = "PriceClass_100"

  origin {
    origin_id                = "site"
    domain_name              = aws_s3_bucket.site.bucket_regional_domain_name
    origin_access_control_id = aws_cloudfront_origin_access_control.site.id
  }

  # The Claims Handling API. No origin path: its stage has the same name as the
  # first path segment.
  origin {
    origin_id   = "claims-api"
    domain_name = module.claims_handling.api_domain

    custom_origin_config {
      http_port              = 80
      https_port             = 443
      origin_protocol_policy = "https-only"
      origin_ssl_protocols   = ["TLSv1.2"]
    }
  }

  # The WebSocket for live updates. No origin path, for the same reason.
  origin {
    origin_id   = "claims-live"
    domain_name = module.claims_handling.socket_domain

    custom_origin_config {
      http_port              = 80
      https_port             = 443
      origin_protocol_policy = "https-only"
      origin_ssl_protocols   = ["TLSv1.2"]
    }
  }

  # What the Dev Panel calls, only in dev (dev_tools.tf). No origin path, as above.
  origin {
    origin_id   = "dev-tools"
    domain_name = module.dev_tools.api_domain

    custom_origin_config {
      http_port              = 80
      https_port             = 443
      origin_protocol_policy = "https-only"
      origin_ssl_protocols   = ["TLSv1.2"]
    }
  }

  # The API on the site's own origin, so it needs no CORS. Every answer belongs to
  # one caller, so nothing is cached.
  ordered_cache_behavior {
    path_pattern               = "/${module.claims_handling.api_stage}/*"
    target_origin_id           = "claims-api"
    allowed_methods            = ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"]
    cached_methods             = ["GET", "HEAD"]
    viewer_protocol_policy     = "https-only"
    compress                   = true
    cache_policy_id            = data.aws_cloudfront_cache_policy.caching_disabled.id
    origin_request_policy_id   = aws_cloudfront_origin_request_policy.api.id
    response_headers_policy_id = aws_cloudfront_response_headers_policy.site.id
  }

  # The WebSocket on the site's own origin. A handshake is a GET whose headers say the
  # rest; `Sec-WebSocket-Protocol`, which holds the token, is one of them, and CloudFront
  # writes no header of it anywhere: this distribution has no logging.
  ordered_cache_behavior {
    path_pattern             = "/${module.claims_handling.socket_stage}"
    target_origin_id         = "claims-live"
    allowed_methods          = ["GET", "HEAD"]
    cached_methods           = ["GET", "HEAD"]
    viewer_protocol_policy   = "https-only"
    compress                 = false
    cache_policy_id          = data.aws_cloudfront_cache_policy.caching_disabled.id
    origin_request_policy_id = aws_cloudfront_origin_request_policy.api.id
  }

  # The dev tools, like the API: no CORS, and the answer is a token, so no cache. With
  # POST, CloudFront takes all seven methods or none; the gateway knows only one.
  ordered_cache_behavior {
    path_pattern               = "/${module.dev_tools.api_stage}/*"
    target_origin_id           = "dev-tools"
    allowed_methods            = ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"]
    cached_methods             = ["GET", "HEAD"]
    viewer_protocol_policy     = "https-only"
    compress                   = true
    cache_policy_id            = data.aws_cloudfront_cache_policy.caching_disabled.id
    origin_request_policy_id   = aws_cloudfront_origin_request_policy.api.id
    response_headers_policy_id = aws_cloudfront_response_headers_policy.site.id
  }

  # Where CloudFront caches, it keeps an origin's error for 10 s by default, so one
  # passing 503 from S3 would reach every visitor until then. That is only the
  # site's own behaviour: the API's use CachingDisabled, which keeps no errors
  # either. No page is named, so the answer itself passes through.
  dynamic "custom_error_response" {
    for_each = [400, 403, 404, 405, 414, 500, 501, 502, 503, 504]

    content {
      error_code            = custom_error_response.value
      error_caching_min_ttl = 0
    }
  }

  # The site's own behaviour. The rewrite is here and not a custom error page,
  # which would cover the API's answers too.
  default_cache_behavior {
    target_origin_id           = "site"
    allowed_methods            = ["GET", "HEAD"]
    cached_methods             = ["GET", "HEAD"]
    viewer_protocol_policy     = "redirect-to-https"
    compress                   = true
    cache_policy_id            = data.aws_cloudfront_cache_policy.caching_optimized.id
    response_headers_policy_id = aws_cloudfront_response_headers_policy.site.id

    function_association {
      event_type   = "viewer-request"
      function_arn = aws_cloudfront_function.spa_rewrite.arn
    }
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  # No custom domain, so CloudFront's own certificate and its minimum TLS version.
  viewer_certificate {
    cloudfront_default_certificate = true
  }
}
