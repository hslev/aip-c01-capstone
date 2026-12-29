# The Persona token service: gives a developer the ID token of a Persona's test user
# (#140). Browsers reach it at /dev-tools/persona-token on the site's own origin.

module "persona_tokens" {
  source = "../../modules/python-lambda"

  name    = "${local.name_prefix}-persona-tokens"
  handler = "persona_tokens.entrypoints.handler.handler"
  artifact = {
    filename = var.persona_tokens_zip
    # try(): tflint evaluates the default path without the zip being built.
    source_code_hash = try(filebase64sha256(var.persona_tokens_zip), "")
  }
  policy_json = data.aws_iam_policy_document.persona_tokens.json
  environment_variables = {
    PERSONA_TOKENS_USER_POOL_ID      = module.foundation.user_pool_id
    PERSONA_TOKENS_WEB_CLIENT_ID     = module.foundation.web_client_id
    PERSONA_TOKENS_MACHINE_CLIENT_ID = module.foundation.machine_client_id
    PERSONA_TOKENS_PERSONA_IDS       = jsonencode(local.persona_ids)
    PERSONA_TOKENS_USERNAME_PREFIX   = local.username_prefix
    PERSONA_TOKENS_PASSWORD_PREFIX   = local.password_prefix
    PERSONA_TOKENS_DEVELOPER_GROUP   = aws_cognito_user_group.developer.name
  }

  # Above the 20 s its two calls may take, below the gateway's 29 s.
  settings = { timeout = 25, memory_size = 512 }
}

data "aws_iam_policy_document" "persona_tokens" {
  # One by one, so a password that isn't a Persona's stays out of reach. No KMS right:
  # the key is SSM's own, which lets the account's roles decrypt through SSM.
  statement {
    sid       = "ReadPersonaPasswords"
    effect    = "Allow"
    actions   = ["ssm:GetParameter"]
    resources = [for id in local.persona_ids : "arn:aws:ssm:${var.region}:${var.aws_account_id}:parameter${local.password_prefix}/${id}/password"]
  }

  statement {
    sid       = "SignInAsPersonas"
    effect    = "Allow"
    actions   = ["cognito-idp:AdminInitiateAuth"]
    resources = [local.user_pool_arn]
  }
}
