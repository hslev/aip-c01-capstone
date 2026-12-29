locals {
  # Every resource this project creates is named <project>-<env>-...
  name_prefix = "${var.project}-${var.environment}"
  site_url    = "https://${aws_cloudfront_distribution.site.domain_name}"

  # One source for the headers: the browser journeys run under the same file.
  frontend = "${path.module}/../../../frontend/web"
  security_headers = {
    for name, value in jsondecode(file("${local.frontend}/security-headers.json")) :
    # The two Cognito origins sign-in calls (managed login and the pool's API), and
    # the bucket the browser sends documents to.
    name => replace(
      replace(value, "AUTH_ORIGINS", "https://${module.foundation.auth_domain} https://cognito-idp.${var.region}.amazonaws.com"),
      "UPLOAD_ORIGIN", module.claims_handling.upload_origin,
    )
  }
  # CloudFront refuses these as custom headers; each has its own setting.
  dedicated_headers = [
    "Content-Security-Policy",
    "Referrer-Policy",
    "X-Content-Type-Options",
    "X-Frame-Options",
  ]

  # What the app reads from config.json; anyone can.
  runtime_config = {
    environment = var.environment
    # Same origin as the site, so the API needs no CORS (cdn.tf).
    apiUrl = "${local.site_url}/${module.claims_handling.api_stage}"
    # The WebSocket, for the same reason.
    liveUrl = "wss://${aws_cloudfront_distribution.site.domain_name}/${module.claims_handling.socket_stage}"
    # The Persona token service's. Only in dev, like the module (dev_tools.tf).
    devToolsUrl = "${local.site_url}/${module.dev_tools.api_stage}"
    cognito = {
      userPoolId       = module.foundation.user_pool_id
      userPoolClientId = module.foundation.web_client_id
      domain           = module.foundation.auth_domain
    }
  }
}
