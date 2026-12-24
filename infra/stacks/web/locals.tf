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
}
