# `cloud` tests read where the site is, instead of a hard-coded host.
resource "aws_ssm_parameter" "site_url" {
  name           = "/${var.project}/${var.environment}/web/site-url"
  type           = "String"
  insecure_value = local.site_url
}
