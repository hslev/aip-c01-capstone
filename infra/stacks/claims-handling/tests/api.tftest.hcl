# Offline: every run plans against a mocked AWS provider, so no credentials
# and no AWS calls are needed.

mock_provider "aws" {
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{}" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/mock" }
  }
  # A real plan doesn't know these yet; the mock would leave the secret out.
  mock_resource "aws_rds_cluster" {
    defaults = {
      arn                = "arn:aws:rds:us-east-1:123456789012:cluster:claims"
      master_user_secret = [{ secret_arn = "arn:aws:secretsmanager:us-east-1:123456789012:secret:claims", kms_key_id = "mock", secret_status = "active" }]
    }
  }
  mock_resource "aws_secretsmanager_secret" {
    defaults = { arn = "arn:aws:secretsmanager:us-east-1:123456789012:secret:policy-index" }
  }
  mock_resource "aws_bedrockagent_knowledge_base" {
    defaults = { arn = "arn:aws:bedrock:us-east-1:123456789012:knowledge-base/MOCKKB0001", id = "MOCKKB0001" }
  }
  mock_resource "aws_bedrockagent_data_source" {
    defaults = { data_source_id = "MOCKDS0001" }
  }
  mock_resource "aws_bedrockagentcore_policy_engine" {
    defaults = {
      policy_engine_arn = "arn:aws:bedrock-agentcore:us-east-1:123456789012:policy-engine/mock-a1b2c3d4e5"
      policy_engine_id  = "mock-a1b2c3d4e5"
    }
  }
  mock_resource "aws_bedrockagentcore_gateway" {
    defaults = {
      gateway_arn = "arn:aws:bedrock-agentcore:us-east-1:123456789012:gateway/mock-a1b2c3d4e5"
      gateway_id  = "mock-a1b2c3d4e5"
      gateway_url = "https://mock-a1b2c3d4e5.gateway.bedrock-agentcore.us-east-1.amazonaws.com/mcp"
    }
  }
  mock_resource "aws_dynamodb_table" {
    defaults = { arn = "arn:aws:dynamodb:us-east-1:123456789012:table/idempotency" }
  }
  mock_resource "aws_cloudwatch_log_group" {
    defaults = { arn = "arn:aws:logs:us-east-1:123456789012:log-group:mock" }
  }
  mock_resource "aws_s3_bucket" {
    defaults = { arn = "arn:aws:s3:::intake" }
  }
  mock_resource "aws_bedrockdataautomation_blueprint" {
    defaults = { arn = "arn:aws:bedrock:us-east-1:123456789012:blueprint/mock" }
  }
  mock_resource "aws_bedrockdataautomation_project" {
    defaults = { arn = "arn:aws:bedrock:us-east-1:123456789012:data-automation-project/mock" }
  }
  mock_resource "aws_lambda_function" {
    defaults = { arn = "arn:aws:lambda:us-east-1:123456789012:function:mock" }
  }
  mock_resource "aws_sfn_state_machine" {
    defaults = { arn = "arn:aws:states:us-east-1:123456789012:stateMachine:mock" }
  }
  mock_resource "aws_cloudwatch_event_rule" {
    defaults = { arn = "arn:aws:events:us-east-1:123456789012:rule/mock" }
  }
  mock_resource "aws_sqs_queue" {
    defaults = {
      arn = "arn:aws:sqs:us-east-1:123456789012:mock"
      url = "https://sqs.us-east-1.amazonaws.com/123456789012/mock"
    }
  }
  mock_resource "aws_apigatewayv2_api" {
    defaults = {
      id            = "mocklive"
      execution_arn = "arn:aws:execute-api:us-east-1:123456789012:mocklive"
    }
  }
  mock_resource "aws_api_gateway_rest_api" {
    defaults = {
      id            = "mockapi"
      execution_arn = "arn:aws:execute-api:us-east-1:123456789012:mockapi"
    }
  }
}

# The provider makes this name.
override_resource {
  target = aws_s3_bucket.intake
  values = { arn = "arn:aws:s3:::intake", bucket = "mock-intake" }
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

run "the_gateway_has_the_documented_routes" {
  command = plan

  assert {
    condition = toset(flatten([
      for path, operations in jsondecode(aws_api_gateway_rest_api.claims.body).paths : [
        for method in keys(operations) : "${upper(method)} ${path}"
      ]
      ])) == toset(flatten([
      for path, operations in jsondecode(file("../../../backend/shared/contracts/openapi/api.json")).paths : [
        for method in keys(operations) : "${upper(method)} ${path}"
      ]
    ]))
    error_message = "The gateway must have every route of the OpenAPI document and no other."
  }

  assert {
    condition     = jsondecode(aws_api_gateway_rest_api.claims.body).components.securitySchemes.staff["x-amazon-apigateway-authorizer"].providerARNs == ["arn:aws:cognito-idp:us-east-1:123456789012:userpool/us-east-1_mockpool"]
    error_message = "The authorizer must use foundation's user pool."
  }
}

# Each request can wake the database, so a loop in a client must not run free.
run "the_stage_is_throttled" {
  command = plan

  assert {
    condition = (
      aws_api_gateway_method_settings.claims.method_path == "*/*"
      && one(aws_api_gateway_method_settings.claims.settings).throttling_rate_limit == 20
      && one(aws_api_gateway_method_settings.claims.settings).throttling_burst_limit == 40
    )
    error_message = "Every route must share 20 requests a second with a burst of 40."
  }
}

run "no_log_can_hold_a_claimants_data" {
  command = plan

  assert {
    condition = (
      one(aws_api_gateway_method_settings.claims.settings).logging_level == "OFF"
      && !one(aws_api_gateway_method_settings.claims.settings).data_trace_enabled
    )
    error_message = "Execution logs hold bodies and headers, so they must stay off."
  }

  assert {
    condition = toset(values(jsondecode(one(aws_api_gateway_stage.claims.access_log_settings).format))) == toset([
      "$context.requestId", "$context.httpMethod", "$context.resourcePath", "$context.status",
      "$context.error.responseType", "$context.authorizer.claims.sub",
      "$context.responseLatency", "$context.integrationLatency",
      "$context.requestTime", "$context.integration.requestId",
    ])
    error_message = "Access logs must hold the route's template, never a real path, a query string or a header."
  }

  # $context.xrayTraceId would always be empty here: the gateway itself isn't traced.
  assert {
    condition     = jsondecode(one(aws_api_gateway_stage.claims.access_log_settings).format).function_request_id == "$context.integration.requestId"
    error_message = "An access log line must lead to the function's own log lines, and from there to the trace."
  }

  assert {
    condition     = aws_api_gateway_stage.claims.xray_tracing_enabled != true
    error_message = "API Gateway's own trace segment holds the real URL, so only the function may be traced."
  }
}

run "the_function_waits_for_the_migrations" {
  command = plan

  assert {
    condition     = module.api.environment_variables["CLAIMS_HANDLING_MIGRATIONS"] == aws_lambda_invocation.migrate.triggers["migrations"]
    error_message = "The API must depend on the migration run, or new code could meet an old schema."
  }

  assert {
    condition     = module.api.handler == "claims_handling_api.handler.handler"
    error_message = "The API must run the api deployable's handler."
  }
}

run "the_function_reaches_its_own_data_only" {
  command = plan

  assert {
    condition = toset(flatten([for s in data.aws_iam_policy_document.api.statement : s.resources])) == toset([
      "arn:aws:dynamodb:us-east-1:123456789012:table/idempotency",
      "arn:aws:s3:::intake/claims/*",
      "arn:aws:states:us-east-1:123456789012:stateMachine:aip-c01-capstone-dev-claims-handling-proof-of-loss",
    ])
    error_message = "Besides the database, the API may use the idempotency table, the uploads and the pipeline."
  }

  assert {
    condition = toset(flatten([
      for s in data.aws_iam_policy_document.api.statement : s.actions if !contains(s.resources, "arn:aws:dynamodb:us-east-1:123456789012:table/idempotency")
    ])) == toset(["s3:GetObjectVersion", "s3:PutObject", "states:SendTaskFailure", "states:SendTaskSuccess"])
    error_message = "The API may grant uploads, link to documents and signal a Review, and nothing else."
  }

  assert {
    condition     = aws_lambda_permission.gateway.source_arn == "arn:aws:execute-api:us-east-1:123456789012:mockapi/*/*"
    error_message = "Only this API may invoke the function."
  }
}

# The table's shape is Powertools' own: another key or attribute name would fail
# only at the first request, or keep keys for ever.
run "idempotency_keys_expire" {
  command = plan

  assert {
    condition = (
      aws_dynamodb_table.idempotency.hash_key == "id"
      && one(aws_dynamodb_table.idempotency.ttl).attribute_name == "expiration"
      && one(aws_dynamodb_table.idempotency.ttl).enabled
    )
    error_message = "The table must match Powertools' key and expire items."
  }
}

run "publishes_where_the_api_is" {
  command = plan

  assert {
    condition = { for p in aws_ssm_parameter.contract : p.name => p.insecure_value } == {
      "/aip-c01-capstone/dev/claims-handling/api-domain"    = "mockapi.execute-api.us-east-1.amazonaws.com"
      "/aip-c01-capstone/dev/claims-handling/api-stage"     = "api"
      "/aip-c01-capstone/dev/claims-handling/socket-domain" = "mocklive.execute-api.us-east-1.amazonaws.com"
      "/aip-c01-capstone/dev/claims-handling/socket-stage"  = "ws"
      # The address a signed upload grant holds (claims_handling.adapters.s3).
      "/aip-c01-capstone/dev/claims-handling/upload-origin" = "https://mock-intake.s3.us-east-1.amazonaws.com"
    }
    error_message = "modules/claims-handling-contract reads exactly these parameters."
  }
}
