# Staff users and their roles: the one identity source for both contexts.

resource "aws_cognito_user_pool" "staff" {
  name = "${local.name_prefix}-staff"

  # Essentials has managed login; the default for old accounts is Lite.
  user_pool_tier      = "ESSENTIALS"
  deletion_protection = "ACTIVE"

  # Sign in with the username or the verified email address.
  alias_attributes         = ["email"]
  auto_verified_attributes = ["email"]

  username_configuration {
    case_sensitive = false
  }

  admin_create_user_config {
    allow_admin_create_user_only = true

    # Cognito's own text ends in "temporary password is {####}.", and with the full
    # stop copied too, sign-in fails. The email is HTML.
    invite_message_template {
      email_subject = "Your flood claims account"
      email_message = join("<br>", [
        "Your username:",
        "{username}",
        "",
        "Your temporary password, for the next 7 days:",
        "{####}",
        "",
        "You choose your own password when you first sign in. Until then, Forgot password doesn't work: ask an admin for a new invitation.",
      ])
      # Never sent, but Cognito refuses a template without it. With "password:" before
      # the placeholder, the secret scan stops at every plan.json.
      sms_message = "{username}, sign in to flood claims with {####}"
    }
  }

  # The user's Region, set by an admin (//infra:users:create). The ID token
  # carries it, but no API reads it yet. Cognito can't change or remove a custom
  # attribute, so the limits are loose here and the user task checks the value.
  schema {
    name                = "region"
    attribute_data_type = "String"
    mutable             = true
    required            = false

    string_attribute_constraints {
      min_length = 1
      max_length = 64
    }
  }

  password_policy {
    minimum_length                   = 14
    require_lowercase                = true
    require_uppercase                = true
    require_numbers                  = true
    require_symbols                  = true
    temporary_password_validity_days = 7
  }

  account_recovery_setting {
    recovery_mechanism {
      name     = "verified_email"
      priority = 1
    }
  }

  lifecycle {
    prevent_destroy = true
  }
}

# A user's role is their one group; the APIs read it from `cognito:groups`.
# Cognito allows many groups per user, so //infra:users:create keeps it to one.
resource "aws_cognito_user_group" "role" {
  for_each = {
    adjuster          = "Handles the Claims assigned to them."
    claims-supervisor = "Oversees the Claims of one Region."
    analyst           = "Explores the portfolio."
    admin             = "Manages staff users."
  }

  name         = each.key
  description  = each.value
  user_pool_id = aws_cognito_user_pool.staff.id
}
