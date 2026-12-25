# Offline: every run plans against a mocked AWS provider, so no credentials
# and no AWS calls are needed.

mock_provider "aws" {
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{}" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/mock" }
  }
  mock_resource "aws_cognito_user_pool" {
    defaults = { id = "us-east-1_mockpool" }
  }
}

# What the bootstrap stack would publish.
override_module {
  target  = module.bootstrap
  outputs = { ops_alarm_topic_arn = "arn:aws:sns:us-east-1:123456789012:aip-c01-capstone-dev-ops-alarm" }
}

# Inputs: tests/terraform.tfvars (shared by every test file).

run "only_an_admin_creates_users" {
  command = plan

  assert {
    condition     = one(aws_cognito_user_pool.staff.admin_create_user_config).allow_admin_create_user_only
    error_message = "Self-sign-up must be off: the pool holds staff only."
  }
}

run "the_user_pool_is_protected_and_on_the_agreed_plan" {
  command = plan

  assert {
    condition     = aws_cognito_user_pool.staff.deletion_protection == "ACTIVE"
    error_message = "Deletion protection must be on: users and their passwords can't be restored."
  }

  assert {
    condition     = aws_cognito_user_pool.staff.user_pool_tier == "ESSENTIALS"
    error_message = "The pool must be on the Essentials plan (managed login; Plus costs more)."
  }
}

run "the_four_roles_are_groups" {
  command = plan

  assert {
    condition = toset([for group in aws_cognito_user_group.role : group.name]) == toset([
      "adjuster", "claims-supervisor", "analyst", "admin",
    ])
    error_message = "The groups must be exactly the four staff roles."
  }

  # A group role would turn a sign-in into AWS credentials.
  assert {
    condition     = alltrue([for group in aws_cognito_user_group.role : group.role_arn == null || group.role_arn == ""])
    error_message = "No role group may carry an IAM role."
  }
}

run "clients_read_a_region_that_only_an_admin_changes" {
  command = plan

  assert {
    condition = anytrue([
      for attribute in aws_cognito_user_pool.staff.schema :
      attribute.name == "region" && attribute.mutable && !attribute.required
    ])
    error_message = "The pool must have a mutable custom attribute `region`, so an admin can move a user."
  }

  # A client's writable attributes are what a signed-in user can change on
  # themselves. An unset list means Cognito's default, so it must be explicit.
  assert {
    condition = alltrue([
      for client in [aws_cognito_user_pool_client.web, aws_cognito_user_pool_client.machine] :
      contains(client.read_attributes, "custom:region")
      && client.write_attributes == toset(["name"])
    ])
    error_message = "Both clients must read custom:region, and may write nothing but the user's own name."
  }
}

run "the_web_client_allows_only_the_code_flow" {
  command = plan

  # No secret: Cognito then accepts a code only with the PKCE verifier the app
  # started with, and nothing secret ships to the browser.
  assert {
    condition     = !aws_cognito_user_pool_client.web.generate_secret
    error_message = "A browser app can't keep a client secret."
  }

  assert {
    condition = (
      aws_cognito_user_pool_client.web.allowed_oauth_flows_user_pool_client
      && aws_cognito_user_pool_client.web.allowed_oauth_flows == toset(["code"])
    )
    error_message = "The web client must allow the authorization code grant only (no implicit flow)."
  }

  # Password flows would let any page collect passwords and trade them for tokens.
  assert {
    condition     = aws_cognito_user_pool_client.web.explicit_auth_flows == toset(["ALLOW_REFRESH_TOKEN_AUTH"])
    error_message = "Outside managed login, the web client may only refresh a session."
  }

  assert {
    condition     = !contains(aws_cognito_user_pool_client.web.allowed_oauth_scopes, "aws.cognito.signin.user.admin")
    error_message = "The browser's token must not reach the user-pool API (it could edit the user)."
  }

  assert {
    condition = (
      aws_cognito_user_pool_client.web.callback_urls == toset(["https://site.example.com/"])
      && aws_cognito_user_pool_client.web.logout_urls == toset(["https://site.example.com/"])
    )
    error_message = "Codes may be sent only to the deployed site's root."
  }

  assert {
    condition     = aws_cognito_user_pool_client.web.enable_token_revocation
    error_message = "Signing out must be able to revoke the refresh token."
  }
}

# Before the first web apply there is no site, but Cognito insists on a callback
# URL. It must lead nowhere: a real host there would receive codes.
run "without_a_site_no_code_can_be_delivered" {
  command = plan

  variables {
    web_origins = []
  }

  assert {
    condition     = alltrue([for url in aws_cognito_user_pool_client.web.callback_urls : endswith(url, ".invalid/")])
    error_message = "The placeholder callback must use the reserved .invalid domain."
  }
}

run "an_origin_with_a_path_is_rejected" {
  command = plan

  variables {
    web_origins = ["https://site.example.com/"]
  }

  expect_failures = [var.web_origins]
}

run "the_machine_client_allows_only_the_admin_password_flow" {
  command = plan

  # The admin flow needs AWS credentials as well as the password, so a leaked
  # password alone signs nobody in.
  assert {
    condition     = aws_cognito_user_pool_client.machine.explicit_auth_flows == toset(["ALLOW_ADMIN_USER_PASSWORD_AUTH"])
    error_message = "The machine client must allow ADMIN_USER_PASSWORD_AUTH and nothing else."
  }

  assert {
    condition     = !aws_cognito_user_pool_client.machine.allowed_oauth_flows_user_pool_client
    error_message = "The machine client must not work with managed login."
  }
}

run "sign_in_uses_the_new_managed_login" {
  command = plan

  assert {
    condition     = aws_cognito_user_pool_domain.staff.managed_login_version == 2
    error_message = "Version 1 is the old hosted UI."
  }
}

run "the_contract_is_published" {
  command = plan

  assert {
    condition = { for key, parameter in aws_ssm_parameter.contract : parameter.name => parameter.insecure_value } == {
      "/aip-c01-capstone/dev/foundation/user-pool-id"        = aws_cognito_user_pool.staff.id
      "/aip-c01-capstone/dev/foundation/web-client-id"       = aws_cognito_user_pool_client.web.id
      "/aip-c01-capstone/dev/foundation/machine-client-id"   = aws_cognito_user_pool_client.machine.id
      "/aip-c01-capstone/dev/foundation/auth-domain"         = "aip-c01-capstone-dev.auth.us-east-1.amazoncognito.com"
      "/aip-c01-capstone/dev/foundation/issuer"              = "https://cognito-idp.us-east-1.amazonaws.com/us-east-1_mockpool"
      "/aip-c01-capstone/dev/foundation/ops-alarm-topic-arn" = "arn:aws:sns:us-east-1:123456789012:aip-c01-capstone-dev-ops-alarm"
    }
    error_message = "Every value foundation-contract reads must be published under /<project>/<env>/foundation/."
  }
}

# Cognito's own email ends in "temporary password is <password>.", and whoever copies
# the full stop too can't sign in.
run "the_invitation_puts_the_password_on_a_line_of_its_own" {
  command = plan

  assert {
    condition = can(regex(
      "<br>\\{####\\}<br>",
      one(one(aws_cognito_user_pool.staff.admin_create_user_config).invite_message_template).email_message,
    ))
    error_message = "Nothing may touch the temporary password in the invitation."
  }

  assert {
    condition = strcontains(
      one(one(aws_cognito_user_pool.staff.admin_create_user_config).invite_message_template).email_message,
      "{username}",
    )
    error_message = "Cognito refuses an invitation without the username."
  }
}

# Without it the plan is fine, but Cognito refuses the apply: the provider sends "".
run "the_invitation_has_the_sms_text_cognito_insists_on" {
  command = plan

  assert {
    condition = alltrue([
      for placeholder in ["{username}", "{####}"] : strcontains(
        coalesce(one(one(aws_cognito_user_pool.staff.admin_create_user_config).invite_message_template).sms_message, "none"),
        placeholder,
      )
    ])
    error_message = "An invitation template needs an SMS text with {username} and {####}."
  }
}
