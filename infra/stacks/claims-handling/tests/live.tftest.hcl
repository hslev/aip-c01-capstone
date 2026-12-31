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
    defaults = { arn = "arn:aws:dynamodb:us-east-1:123456789012:table/connections" }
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

run "only_a_handshake_with_a_token_gets_in" {
  command = plan

  assert {
    condition = { for key, route in aws_apigatewayv2_route.live : key => route.authorization_type } == {
      "$connect"    = "CUSTOM"
      "$disconnect" = "NONE"
    }
    error_message = "Opening a connection needs the authorizer, and a page may send no message at all."
  }

  # The header, not the query string: a URL ends up in logs and histories.
  assert {
    condition = (
      aws_apigatewayv2_authorizer.live.authorizer_type == "REQUEST"
      && aws_apigatewayv2_authorizer.live.identity_sources == toset(["route.request.header.Sec-WebSocket-Protocol"])
    )
    error_message = "The token must travel as a subprotocol."
  }

  assert {
    condition = (
      module.live["authorizer"].environment_variables["CLAIMS_HANDLING_TOKEN_ISSUER"] == "https://cognito-idp.us-east-1.amazonaws.com/us-east-1_mockpool"
      && jsondecode(module.live["authorizer"].environment_variables["CLAIMS_HANDLING_TOKEN_AUDIENCES"]) == ["mock-web-client", "mock-machine-client"]
    )
    error_message = "The authorizer must take tokens of foundation's user pool and app clients only."
  }
}

run "each_function_runs_its_own_handler_and_may_do_its_own_job_only" {
  command = plan

  assert {
    condition = { for name, function in module.live : name => function.handler } == {
      authorizer = "claims_handling_live.authorizer.handler"
      connect    = "claims_handling_live.connect.handler"
      disconnect = "claims_handling_live.disconnect.handler"
      notifier   = "claims_handling_live.notifier.handler"
    }
    error_message = "Every function must run its own handler."
  }

  assert {
    condition     = length(distinct([for function in module.live : function.role_name])) == 4
    error_message = "Every function must have a role of its own."
  }

  assert {
    condition = { for s in data.aws_iam_policy_document.live_notifier.statement : one(s.actions) => one(s.resources) } == {
      "dynamodb:Query"                = "arn:aws:dynamodb:us-east-1:123456789012:table/connections/index/adjuster"
      "dynamodb:DeleteItem"           = "arn:aws:dynamodb:us-east-1:123456789012:table/connections"
      "execute-api:ManageConnections" = "arn:aws:execute-api:us-east-1:123456789012:mocklive/ws/POST/@connections/*"
      "sqs:SendMessage"               = "arn:aws:sqs:us-east-1:123456789012:mock"
    }
    error_message = "The notifier may find, forget and send to connections, and keep what failed."
  }

  assert {
    condition = (
      one(data.aws_iam_policy_document.live_connect.statement).actions == toset(["dynamodb:PutItem"])
      && one(data.aws_iam_policy_document.live_disconnect.statement).actions == toset(["dynamodb:DeleteItem"])
      && one(data.aws_iam_policy_document.live_authorizer.statement).effect == "Deny"
    )
    error_message = "Only the notifier may send to connections; the other three can't."
  }
}

run "the_socket_logs_no_token" {
  command = plan

  assert {
    condition = (
      one(aws_apigatewayv2_stage.live.default_route_settings).logging_level == "OFF"
      && !one(aws_apigatewayv2_stage.live.default_route_settings).data_trace_enabled
    )
    error_message = "Execution logs hold the handshake's headers, so they must stay off."
  }

  assert {
    condition = toset(values(jsondecode(one(aws_apigatewayv2_stage.live.access_log_settings).format))) == toset([
      "$context.requestTime", "$context.requestId", "$context.connectionId", "$context.routeKey",
      "$context.eventType", "$context.status", "$context.error.responseType",
      "$context.authorizer.sub", "$context.integrationLatency",
    ])
    error_message = "Access logs must hold no header, no path, no query string and no error text."
  }
}

run "the_socket_is_throttled_and_costs_no_custom_metrics" {
  command = plan

  assert {
    condition = (
      one(aws_apigatewayv2_stage.live.default_route_settings).throttling_rate_limit == 20
      && one(aws_apigatewayv2_stage.live.default_route_settings).throttling_burst_limit == 40
      && !one(aws_apigatewayv2_stage.live.default_route_settings).detailed_metrics_enabled
    )
    error_message = "A page that reconnects in a loop must not run free."
  }
}

# The adapter's own names: another one would fail only at the first connection, or
# keep connections for ever.
run "connections_are_found_by_adjuster_and_expire" {
  command = plan

  assert {
    condition = (
      aws_dynamodb_table.connections.hash_key == "connection_id"
      && one(aws_dynamodb_table.connections.global_secondary_index).name == "adjuster"
      && one(aws_dynamodb_table.connections.global_secondary_index).hash_key == "adjuster"
      && one(aws_dynamodb_table.connections.ttl).attribute_name == "expires_at"
      && one(aws_dynamodb_table.connections.ttl).enabled
    )
    error_message = "The table must match claims_handling.adapters.connections."
  }
}

run "a_state_change_reaches_the_notifier_or_the_queue" {
  command = plan

  assert {
    condition = (
      jsondecode(aws_cloudwatch_event_rule.claim_state_changed.event_pattern).source == ["claims-handling"]
      && jsondecode(aws_cloudwatch_event_rule.claim_state_changed.event_pattern).detail-type == ["ClaimStateChanged"]
      && strcontains(file("../../../backend/claims-handling/core/src/claims_handling/adapters/claim_events.py"), "SOURCE = \"claims-handling\"")
      && strcontains(file("../../../backend/claims-handling/core/src/claims_handling/adapters/claim_events.py"), "DETAIL_TYPE = \"ClaimStateChanged\"")
    )
    error_message = "The rule must match the event as the pipeline writes it."
  }

  # EventBridge reports what it couldn't hand over, Lambda what the function couldn't do.
  assert {
    condition = (
      one(aws_cloudwatch_event_target.notifier.dead_letter_config).arn == "arn:aws:sqs:us-east-1:123456789012:mock"
      && one(one(aws_lambda_function_event_invoke_config.notifier.destination_config).on_failure).destination == "arn:aws:sqs:us-east-1:123456789012:mock"
    )
    error_message = "Both ways to lose a message must end in the queue that the alarm watches."
  }

  assert {
    condition     = one(one(data.aws_iam_policy_document.undelivered_live_updates.statement).condition).values == tolist(["arn:aws:events:us-east-1:123456789012:rule/mock"])
    error_message = "Of EventBridge's rules only this one may write to the queue."
  }
}
