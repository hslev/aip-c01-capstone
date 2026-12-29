# Offline: every run plans against a mocked AWS provider, so no credentials
# and no AWS calls are needed.

mock_provider "aws" {
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{}" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/mock" }
  }
  mock_resource "aws_cloudwatch_log_group" {
    defaults = { arn = "arn:aws:logs:us-east-1:123456789012:log-group:mock" }
  }
  mock_resource "aws_lambda_function" {
    defaults = { arn = "arn:aws:lambda:us-east-1:123456789012:function:mock" }
  }
  mock_resource "aws_api_gateway_rest_api" {
    defaults = {
      id            = "mockapi"
      execution_arn = "arn:aws:execute-api:us-east-1:123456789012:mockapi"
    }
  }
}

# What the foundation stack would publish.
override_module {
  target = module.foundation
  outputs = {
    user_pool_id        = "us-east-1_mockpool"
    web_client_id       = "mock-web-client"
    machine_client_id   = "mock-machine-client"
    auth_domain         = "auth.example.com"
    issuer              = "https://cognito-idp.us-east-1.amazonaws.com/us-east-1_mockpool"
    ops_alarm_topic_arn = "arn:aws:sns:us-east-1:123456789012:aip-c01-capstone-dev-ops-alarm"
  }
}

# Inputs: tests/terraform.tfvars (shared by every test file).

# The reason this stack exists (ADR dev-only-infrastructure-in-one-stack). Don't add
# prod here when the other stacks get it.
run "dev_tools_never_exist_outside_dev" {
  command = plan

  variables {
    environment = "prod"
  }

  expect_failures = [var.environment]
}

run "a_developer_is_a_cognito_group_in_foundations_pool" {
  command = plan

  assert {
    condition = (
      aws_cognito_user_group.developer.name == "developer"
      && aws_cognito_user_group.developer.user_pool_id == "us-east-1_mockpool"
    )
    error_message = "staff-users and the web app name the group `developer` too, each in code with a test of its own; change them together."
  }

  assert {
    condition     = aws_cognito_user_group.developer.role_arn == null
    error_message = "The group must give no AWS rights."
  }
}

# The five ids are written out, so a new Persona is a decision made here too.
run "the_function_can_sign_in_as_the_personas_and_nothing_else" {
  command = plan

  assert {
    condition = {
      for s in data.aws_iam_policy_document.persona_tokens.statement : one(s.actions) => s.resources
      } == {
      "ssm:GetParameter" = toset([
        "arn:aws:ssm:us-east-1:123456789012:parameter/aip-c01-capstone/dev/personas/adjuster-fl/password",
        "arn:aws:ssm:us-east-1:123456789012:parameter/aip-c01-capstone/dev/personas/adjuster-tx/password",
        "arn:aws:ssm:us-east-1:123456789012:parameter/aip-c01-capstone/dev/personas/supervisor-fl/password",
        "arn:aws:ssm:us-east-1:123456789012:parameter/aip-c01-capstone/dev/personas/analyst/password",
        "arn:aws:ssm:us-east-1:123456789012:parameter/aip-c01-capstone/dev/personas/admin/password",
      ])
      "cognito-idp:AdminInitiateAuth" = toset(["arn:aws:cognito-idp:us-east-1:123456789012:userpool/us-east-1_mockpool"])
    }
    error_message = "The function may read exactly the five Personas' passwords and sign in to this pool only."
  }

  assert {
    condition     = alltrue([for s in data.aws_iam_policy_document.persona_tokens.statement : s.effect == "Allow"])
    error_message = "The statements above are the function's rights."
  }
}

run "the_function_knows_whom_to_serve" {
  command = plan

  assert {
    condition = {
      for name, value in module.persona_tokens.environment_variables : name => value if startswith(name, "PERSONA_TOKENS_")
      } == {
      PERSONA_TOKENS_USER_POOL_ID      = "us-east-1_mockpool"
      PERSONA_TOKENS_WEB_CLIENT_ID     = "mock-web-client"
      PERSONA_TOKENS_MACHINE_CLIENT_ID = "mock-machine-client"
      PERSONA_TOKENS_PERSONA_IDS       = "[\"adjuster-fl\",\"adjuster-tx\",\"supervisor-fl\",\"analyst\",\"admin\"]"
      PERSONA_TOKENS_USERNAME_PREFIX   = "persona-"
      PERSONA_TOKENS_PASSWORD_PREFIX   = "/aip-c01-capstone/dev/personas"
      PERSONA_TOKENS_DEVELOPER_GROUP   = "developer"
    }
    error_message = "The names and values must match the package's Settings, and none may be a secret. staff-users' own test pins the same two prefixes: `users:personas` makes the users and the parameters."
  }

  assert {
    condition     = module.persona_tokens.handler == "persona_tokens.entrypoints.handler.handler"
    error_message = "The function must run the handler the package declares."
  }
}

run "the_gateway_has_one_route_behind_the_pool" {
  command = plan

  assert {
    condition = [
      for path, operations in jsondecode(aws_api_gateway_rest_api.dev_tools.body).paths : { (path) = keys(operations) }
    ] == [{ "/persona-token" = ["post"] }]
    error_message = "POST /persona-token must be the only route: without OPTIONS there is no CORS."
  }

  assert {
    condition = (
      jsondecode(aws_api_gateway_rest_api.dev_tools.body).paths["/persona-token"].post.security == [{ staff = [] }]
      && jsondecode(aws_api_gateway_rest_api.dev_tools.body).components.securitySchemes.staff["x-amazon-apigateway-authorizer"].providerARNs == ["arn:aws:cognito-idp:us-east-1:123456789012:userpool/us-east-1_mockpool"]
    )
    error_message = "The gateway must refuse everyone without a valid token of foundation's pool."
  }

  assert {
    condition     = one(aws_api_gateway_rest_api.dev_tools.endpoint_configuration).types == tolist(["REGIONAL"])
    error_message = "CloudFront is in front already."
  }
}

run "the_stage_is_throttled" {
  command = plan

  assert {
    condition = (
      aws_api_gateway_method_settings.dev_tools.method_path == "*/*"
      && one(aws_api_gateway_method_settings.dev_tools.settings).throttling_rate_limit == 2
      && one(aws_api_gateway_method_settings.dev_tools.settings).throttling_burst_limit == 10
    )
    error_message = "The service must share 2 requests a second with a burst of 10."
  }
}

run "no_log_can_hold_a_token" {
  command = plan

  assert {
    condition = (
      one(aws_api_gateway_method_settings.dev_tools.settings).logging_level == "OFF"
      && !one(aws_api_gateway_method_settings.dev_tools.settings).data_trace_enabled
      && aws_api_gateway_stage.dev_tools.xray_tracing_enabled != true
    )
    error_message = "Execution logs hold bodies and headers, so they must stay off, like the gateway's own trace."
  }

  # The Claims API's fields, written out: the two stacks' logs are read together.
  assert {
    condition = jsondecode(one(aws_api_gateway_stage.dev_tools.access_log_settings).format) == {
      time                = "$context.requestTime"
      request_id          = "$context.requestId"
      function_request_id = "$context.integration.requestId"
      method              = "$context.httpMethod"
      route               = "$context.resourcePath"
      status              = "$context.status"
      gateway_error       = "$context.error.responseType"
      sub                 = "$context.authorizer.claims.sub"
      duration_ms         = "$context.responseLatency"
      integration_ms      = "$context.integrationLatency"
    }
    error_message = "Access logs must hold the same fields as the Claims API's."
  }

  # The function's own log group is python-lambda's, whose tests hold the same 30 days.
  assert {
    condition = (
      aws_cloudwatch_log_group.api_access.name == "/aws/apigateway/aip-c01-capstone-dev-dev-tools-api"
      && aws_cloudwatch_log_group.api_access.retention_in_days == 30
    )
    error_message = "Access logs are kept for 30 days, under a name CI may manage."
  }
}

# The paths are the interface to the web stack: modules/dev-tools-contract reads them.
run "the_contract_says_where_the_api_is" {
  command = plan

  assert {
    condition = { for parameter in aws_ssm_parameter.contract : parameter.name => parameter.insecure_value } == {
      "/aip-c01-capstone/dev/dev-tools/api-domain" = "mockapi.execute-api.us-east-1.amazonaws.com"
      "/aip-c01-capstone/dev/dev-tools/api-stage"  = "dev-tools"
    }
    error_message = "The stack must publish exactly what modules/dev-tools-contract reads."
  }
}
