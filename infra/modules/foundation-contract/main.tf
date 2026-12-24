data "aws_ssm_parameter" "contract" {
  for_each = toset([
    "user-pool-id",
    "web-client-id",
    "machine-client-id",
    "auth-domain",
    "issuer",
  ])

  name = "/${var.project}/${var.environment}/foundation/${each.key}"
}
