# The stack's published interface. Other stacks read these parameters through
# modules/foundation-contract, never this stack's state or resources. All of it
# is public: the web app ships it to every browser.

resource "aws_ssm_parameter" "contract" {
  for_each = {
    user-pool-id      = aws_cognito_user_pool.staff.id
    web-client-id     = aws_cognito_user_pool_client.web.id
    machine-client-id = aws_cognito_user_pool_client.machine.id
    auth-domain       = "${aws_cognito_user_pool_domain.staff.domain}.auth.${var.region}.amazoncognito.com"
    issuer            = "https://cognito-idp.${var.region}.amazonaws.com/${aws_cognito_user_pool.staff.id}"
  }

  name = "/${var.project}/${var.environment}/foundation/${each.key}"
  type = "String"
  # insecure_value: not a secret, so plans show it.
  insecure_value = each.value
}
