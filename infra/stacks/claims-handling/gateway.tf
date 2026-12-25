# The gateway takes its routes from the API's OpenAPI document, so a route exists
# here exactly when the code has it.

module "api_body" {
  source = "../../modules/rest-api-body"

  document      = file("${path.module}/../../../backend/shared/contracts/openapi/api.json")
  function_arn  = module.api.function_arn
  user_pool_arn = "arn:aws:cognito-idp:${var.region}:${var.aws_account_id}:userpool/${module.foundation.user_pool_id}"
  region        = var.region
}

resource "aws_api_gateway_rest_api" "claims" {
  name        = "${local.name_prefix}-api"
  description = "Claims Handling API"
  body        = module.api_body.json

  # CloudFront is in front already; an edge-optimized API would add a second one.
  endpoint_configuration {
    types = ["REGIONAL"]
  }
}

# A deployment is a snapshot, so each change to the body needs a new one.
resource "aws_api_gateway_deployment" "claims" {
  rest_api_id = aws_api_gateway_rest_api.claims.id

  triggers = {
    body = sha256(module.api_body.json)
  }

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_api_gateway_stage" "claims" {
  rest_api_id   = aws_api_gateway_rest_api.claims.id
  deployment_id = aws_api_gateway_deployment.claims.id
  # CloudFront passes /api/claims on as it is, and API Gateway reads the first
  # segment as the stage. No path has to be rewritten.
  stage_name = "api"

  # No xray_tracing_enabled: API Gateway's own trace segment holds the real URL and the
  # client's address. A request's trace starts at the function.

  # The account's logging role is in the foundation stack, applied before this one.
  access_log_settings {
    destination_arn = aws_cloudwatch_log_group.api_access.arn
    # The route's template, never the real path, query string or a header: those
    # can hold ids and the token.
    format = jsonencode({
      time       = "$context.requestTime"
      request_id = "$context.requestId"
      # Lambda's id of the invocation; "-" if the function wasn't called. The gateway
      # isn't traced, so it knows no trace id: the function's log has it (DEVS.md).
      function_request_id = "$context.integration.requestId"

      method         = "$context.httpMethod"
      route          = "$context.resourcePath"
      status         = "$context.status"
      gateway_error  = "$context.error.responseType"
      sub            = "$context.authorizer.claims.sub"
      duration_ms    = "$context.responseLatency"
      integration_ms = "$context.integrationLatency"
    })
  }
}

# Throttling protects the bill: every request can wake the database.
resource "aws_api_gateway_method_settings" "claims" {
  rest_api_id = aws_api_gateway_rest_api.claims.id
  stage_name  = aws_api_gateway_stage.claims.stage_name
  method_path = "*/*"

  settings {
    throttling_rate_limit  = 20
    throttling_burst_limit = 40
    # Execution logs would hold bodies and headers.
    logging_level      = "OFF"
    data_trace_enabled = false
  }
}

resource "aws_cloudwatch_log_group" "api_access" {
  name              = "/aws/apigateway/${local.name_prefix}-api"
  retention_in_days = 30
}

resource "aws_lambda_permission" "gateway" {
  statement_id  = "AllowThisApi"
  action        = "lambda:InvokeFunction"
  function_name = module.api.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_api_gateway_rest_api.claims.execution_arn}/*/*"
}
