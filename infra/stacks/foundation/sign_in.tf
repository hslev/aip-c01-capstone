# How staff and machines sign in to the user pool.

# Managed login at https://<name_prefix>.auth.<region>.amazoncognito.com. The
# prefix is unique per region across all of AWS.
resource "aws_cognito_user_pool_domain" "staff" {
  domain                = local.name_prefix
  user_pool_id          = aws_cognito_user_pool.staff.id
  managed_login_version = 2
}

# The browser app. It has no secret, so Cognito relies on PKCE.
resource "aws_cognito_user_pool_client" "web" {
  name         = "${local.name_prefix}-web"
  user_pool_id = aws_cognito_user_pool.staff.id

  generate_secret                      = false
  allowed_oauth_flows_user_pool_client = true
  allowed_oauth_flows                  = ["code"]
  allowed_oauth_scopes                 = ["openid", "email", "profile"]
  supported_identity_providers         = ["COGNITO"]
  callback_urls                        = local.web_urls
  logout_urls                          = local.web_urls

  explicit_auth_flows           = ["ALLOW_REFRESH_TOKEN_AUTH"]
  prevent_user_existence_errors = "ENABLED"
  enable_token_revocation       = true

  read_attributes  = local.client_read_attributes
  write_attributes = local.client_write_attributes

  # A working day without signing in again. The web app's cookies live as long
  # (SESSION_DAYS in frontend/web/src/shared/auth/cognito-auth-api.ts).
  id_token_validity      = 1
  access_token_validity  = 1
  refresh_token_validity = 1
  token_validity_units {
    id_token      = "hours"
    access_token  = "hours"
    refresh_token = "days"
  }
}

# Managed login shows an error page for a client without a style.
resource "aws_cognito_managed_login_branding" "web" {
  user_pool_id                = aws_cognito_user_pool.staff.id
  client_id                   = aws_cognito_user_pool_client.web.id
  use_cognito_provided_values = true
}

# Evals and `cloud` tests, signing in as an ordinary user. The admin flow needs
# AWS credentials (cognito-idp:AdminInitiateAuth) on top of the password.
resource "aws_cognito_user_pool_client" "machine" {
  name         = "${local.name_prefix}-machine"
  user_pool_id = aws_cognito_user_pool.staff.id

  generate_secret                      = false
  allowed_oauth_flows_user_pool_client = false
  explicit_auth_flows                  = ["ALLOW_ADMIN_USER_PASSWORD_AUTH"]
  prevent_user_existence_errors        = "ENABLED"
  enable_token_revocation              = true

  read_attributes  = local.client_read_attributes
  write_attributes = local.client_write_attributes

  id_token_validity     = 1
  access_token_validity = 1
  token_validity_units {
    id_token     = "hours"
    access_token = "hours"
  }
}
