# In front of the function, so that nobody without a token of the pool gets as far as
# our code.

module "api_body" {
  source = "../../modules/rest-api-body"

  # Written here and not in backend/shared/contracts: only the Dev Panel calls it, and
  # the published contracts are what exists in every environment.
  document = jsonencode({
    info = { title = "Dev tools", version = "1" }
    paths = {
      "/persona-token" = {
        post = {
          operationId = "issue_persona_token"
          requestBody = { required = true }
        }
      }
    }
  })
  function_arn  = module.persona_tokens.function_arn
  user_pool_arn = local.user_pool_arn
  region        = var.region
}

resource "aws_api_gateway_rest_api" "dev_tools" {
  name        = "${local.name_prefix}-api"
  description = "Tools of the Dev Panel. Only in dev."
  body        = module.api_body.json

  # CloudFront is in front already; an edge-optimized API would add a second one.
  endpoint_configuration {
    types = ["REGIONAL"]
  }
}

# A deployment is a snapshot, so each change to the body needs a new one.
resource "aws_api_gateway_deployment" "dev_tools" {
  rest_api_id = aws_api_gateway_rest_api.dev_tools.id

  triggers = {
    body = sha256(module.api_body.json)
  }

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_api_gateway_stage" "dev_tools" {
  rest_api_id   = aws_api_gateway_rest_api.dev_tools.id
  deployment_id = aws_api_gateway_deployment.dev_tools.id
  # CloudFront passes /dev-tools/persona-token on as it is, and API Gateway reads the
  # first segment as the stage. No path has to be rewritten.
  stage_name = "dev-tools"

  # The same as the Claims API's (stacks/claims-handling/gateway.tf, which has the
  # reasons): no xray_tracing_enabled, and these fields.
  access_log_settings {
    destination_arn = aws_cloudwatch_log_group.api_access.arn
    format = jsonencode({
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
    })
  }
}

# A few developers switching by hand; anything faster is a loop.
resource "aws_api_gateway_method_settings" "dev_tools" {
  rest_api_id = aws_api_gateway_rest_api.dev_tools.id
  stage_name  = aws_api_gateway_stage.dev_tools.stage_name
  method_path = "*/*"

  settings {
    throttling_rate_limit  = 2
    throttling_burst_limit = 10
    # Execution logs would hold bodies and headers: tokens of both users.
    logging_level      = "OFF"
    data_trace_enabled = false
  }
}

# No alarm: when this fails, the developer in front of it sees so.
resource "aws_cloudwatch_log_group" "api_access" {
  name              = "/aws/apigateway/${local.name_prefix}-api"
  retention_in_days = 30
}

resource "aws_lambda_permission" "gateway" {
  statement_id  = "AllowThisApi"
  action        = "lambda:InvokeFunction"
  function_name = module.persona_tokens.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_api_gateway_rest_api.dev_tools.execution_arn}/*/*"
}
