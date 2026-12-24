output "auth_domain" {
  description = "Host of Cognito managed login."
  value       = aws_ssm_parameter.contract["auth-domain"].insecure_value
}

output "web_callback_urls" {
  description = "Where managed login may send users back to; must include the web stack's site_url plus a slash."
  value       = local.web_urls
}
