# Live updates (#119): the pipeline announces a Claim's new state on the default event
# bus, and the notifier tells the assigned Adjuster's open pages to ask the API again.
# The browser reaches the WebSocket at /ws on the site's own origin (the web stack's
# CloudFront). It can send nothing: only $connect and $disconnect have a route.

locals {
  # CloudFront passes /ws on as it is, and API Gateway reads it as the stage.
  live_stage      = "ws"
  default_bus_arn = "arn:aws:events:${var.region}:${var.aws_account_id}:event-bus/default"

  # Every function gets every setting; its role decides what it can use.
  live_environment = {
    CLAIMS_HANDLING_TOKEN_ISSUER = module.foundation.issuer
    # The machine client's users are the evals and the `cloud` tests, as for the API.
    CLAIMS_HANDLING_TOKEN_AUDIENCES   = jsonencode([module.foundation.web_client_id, module.foundation.machine_client_id])
    CLAIMS_HANDLING_CONNECTIONS_TABLE = aws_dynamodb_table.connections.name
    CLAIMS_HANDLING_SOCKET_ENDPOINT   = "https://${aws_apigatewayv2_api.live.id}.execute-api.${var.region}.amazonaws.com/${local.live_stage}"
  }

  live_functions = {
    authorizer = { policy_json = data.aws_iam_policy_document.live_authorizer.json }
    connect    = { policy_json = data.aws_iam_policy_document.live_connect.json }
    disconnect = { policy_json = data.aws_iam_policy_document.live_disconnect.json }
    notifier   = { policy_json = data.aws_iam_policy_document.live_notifier.json }
  }

  # What a route of the WebSocket API calls, by its key.
  live_routes = { "$connect" = "connect", "$disconnect" = "disconnect" }
}

module "live" {
  source   = "../../modules/python-lambda"
  for_each = local.live_functions

  name    = "${local.name_prefix}-live-${each.key}"
  handler = "claims_handling_live.${each.key}.handler"
  artifact = {
    filename = var.live_zip
    # try(): tflint evaluates the default path without the zip being built.
    source_code_hash = try(filebase64sha256(var.live_zip), "")
  }
  policy_json           = each.value.policy_json
  environment_variables = local.live_environment

  # Somebody waits for the handshake, which API Gateway gives up after 29 s. The memory
  # is for the tracing layer.
  settings = { timeout = 20, memory_size = 512 }
}

# Every call it makes is to Cognito's public keys, which needs no right. A role can't
# have an empty policy, so this names one it must never get.
data "aws_iam_policy_document" "live_authorizer" {
  statement {
    sid       = "NeverSends"
    effect    = "Deny"
    actions   = ["execute-api:ManageConnections"]
    resources = ["${aws_apigatewayv2_api.live.execution_arn}/*"]
  }
}

data "aws_iam_policy_document" "live_connect" {
  statement {
    sid       = "RememberConnections"
    effect    = "Allow"
    actions   = ["dynamodb:PutItem"]
    resources = [aws_dynamodb_table.connections.arn]
  }
}

data "aws_iam_policy_document" "live_disconnect" {
  statement {
    sid       = "ForgetConnections"
    effect    = "Allow"
    actions   = ["dynamodb:DeleteItem"]
    resources = [aws_dynamodb_table.connections.arn]
  }
}

data "aws_iam_policy_document" "live_notifier" {
  statement {
    sid       = "FindAnAdjustersConnections"
    effect    = "Allow"
    actions   = ["dynamodb:Query"]
    resources = ["${aws_dynamodb_table.connections.arn}/index/adjuster"]
  }

  statement {
    sid       = "ForgetStaleConnections"
    effect    = "Allow"
    actions   = ["dynamodb:DeleteItem"]
    resources = [aws_dynamodb_table.connections.arn]
  }

  # POST sends a message. GET would tell about a connection and DELETE close it.
  statement {
    sid       = "SendMessages"
    effect    = "Allow"
    actions   = ["execute-api:ManageConnections"]
    resources = ["${aws_apigatewayv2_api.live.execution_arn}/${local.live_stage}/POST/@connections/*"]
  }

  statement {
    sid       = "KeepWhatFailed"
    effect    = "Allow"
    actions   = ["sqs:SendMessage"]
    resources = [aws_sqs_queue.undelivered_live_updates.arn]
  }
}

# Who has a page open. Ids only, for two hours; losing it costs a page a message until
# it connects again, so it has no backups and no prevent_destroy.
resource "aws_dynamodb_table" "connections" {
  name         = "${local.name_prefix}-connections"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "connection_id"

  attribute {
    name = "connection_id"
    type = "S"
  }

  # The Adjuster's `sub`.
  attribute {
    name = "adjuster"
    type = "S"
  }

  global_secondary_index {
    name            = "adjuster"
    hash_key        = "adjuster"
    projection_type = "KEYS_ONLY"
  }

  ttl {
    attribute_name = "expires_at"
    enabled        = true
  }
}

resource "aws_apigatewayv2_api" "live" {
  name          = "${local.name_prefix}-live"
  description   = "Tells an Adjuster's open pages that a Claim changed"
  protocol_type = "WEBSOCKET"
  # Required. No message has a route, so API Gateway answers each with an error.
  route_selection_expression = "$request.body.action"
}

resource "aws_apigatewayv2_authorizer" "live" {
  api_id          = aws_apigatewayv2_api.live.id
  name            = "cognito-id-token"
  authorizer_type = "REQUEST"
  authorizer_uri  = "arn:aws:apigateway:${var.region}:lambda:path/2015-03-31/functions/${module.live["authorizer"].function_arn}/invocations"
  # Without the header API Gateway answers 401 itself. Never a query string: URLs end
  # up in logs and histories.
  identity_sources = ["route.request.header.Sec-WebSocket-Protocol"]
}

resource "aws_apigatewayv2_integration" "live" {
  for_each = local.live_routes

  api_id             = aws_apigatewayv2_api.live.id
  integration_type   = "AWS_PROXY"
  integration_method = "POST"
  integration_uri    = "arn:aws:apigateway:${var.region}:lambda:path/2015-03-31/functions/${module.live[each.value].function_arn}/invocations"
}

resource "aws_apigatewayv2_route" "live" {
  for_each = local.live_routes

  api_id    = aws_apigatewayv2_api.live.id
  route_key = each.key
  target    = "integrations/${aws_apigatewayv2_integration.live[each.key].id}"
  # Only $connect can have an authorizer; what it said holds for the whole connection.
  authorization_type = each.key == "$connect" ? "CUSTOM" : "NONE"
  authorizer_id      = each.key == "$connect" ? aws_apigatewayv2_authorizer.live.id : null
}

# A WebSocket API can't deploy itself, so each change needs a new snapshot.
resource "aws_apigatewayv2_deployment" "live" {
  api_id = aws_apigatewayv2_api.live.id

  triggers = {
    routes = sha256(jsonencode([aws_apigatewayv2_route.live, aws_apigatewayv2_integration.live, aws_apigatewayv2_authorizer.live]))
  }

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_apigatewayv2_stage" "live" {
  api_id        = aws_apigatewayv2_api.live.id
  deployment_id = aws_apigatewayv2_deployment.live.id
  name          = local.live_stage

  default_route_settings {
    throttling_rate_limit  = 20
    throttling_burst_limit = 40
    # Execution logs would hold the handshake's headers, and one of them is the token.
    logging_level      = "OFF"
    data_trace_enabled = false
    # Per route they would be custom metrics on the bill.
    detailed_metrics_enabled = false
  }

  # The account's logging role is in the foundation stack, applied before this one.
  access_log_settings {
    destination_arn = aws_cloudwatch_log_group.live_access.arn
    # Names and ids that API Gateway made. Never a header, which can hold the token, nor
    # an error's text, which can quote one.
    format = jsonencode({
      time          = "$context.requestTime"
      request_id    = "$context.requestId"
      connection_id = "$context.connectionId"
      route         = "$context.routeKey"
      event         = "$context.eventType"
      status        = "$context.status"
      gateway_error = "$context.error.responseType"
      # The authorizer sets it.
      sub            = "$context.authorizer.sub"
      integration_ms = "$context.integrationLatency"
    })
  }
}

resource "aws_cloudwatch_log_group" "live_access" {
  name              = "/aws/apigateway/${local.name_prefix}-live"
  retention_in_days = 30
}

resource "aws_lambda_permission" "live_authorizer" {
  statement_id  = "AllowThisApi"
  action        = "lambda:InvokeFunction"
  function_name = module.live["authorizer"].function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.live.execution_arn}/authorizers/${aws_apigatewayv2_authorizer.live.id}"
}

resource "aws_lambda_permission" "live_routes" {
  for_each = local.live_routes

  statement_id  = "AllowThisApi"
  action        = "lambda:InvokeFunction"
  function_name = module.live[each.value].function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.live.execution_arn}/${local.live_stage}/${each.key}"
}

# As in the code: claims_handling.adapters.claim_events.
resource "aws_cloudwatch_event_rule" "claim_state_changed" {
  name        = "${local.name_prefix}-claim-state-changed"
  description = "Tells the notifier that a Claim changed"
  event_pattern = jsonencode({
    source      = ["claims-handling"]
    detail-type = ["ClaimStateChanged"]
  })
}

# News of five minutes ago is no news: the page has asked again by then. The queue
# takes what EventBridge couldn't hand over; what the function couldn't do comes to
# the same queue from Lambda (below).
resource "aws_cloudwatch_event_target" "notifier" {
  rule = aws_cloudwatch_event_rule.claim_state_changed.name
  arn  = module.live["notifier"].function_arn

  retry_policy {
    maximum_event_age_in_seconds = 300
    maximum_retry_attempts       = 2
  }
  dead_letter_config {
    arn = aws_sqs_queue.undelivered_live_updates.arn
  }
}

resource "aws_lambda_permission" "claim_state_changed" {
  statement_id   = "ClaimStateChanged"
  action         = "lambda:InvokeFunction"
  function_name  = module.live["notifier"].function_name
  principal      = "events.amazonaws.com"
  source_arn     = aws_cloudwatch_event_rule.claim_state_changed.arn
  source_account = var.aws_account_id
}

# To EventBridge an event is delivered once Lambda has taken it, so a function that
# fails is Lambda's to try again and to report.
resource "aws_lambda_function_event_invoke_config" "notifier" {
  function_name                = module.live["notifier"].function_name
  maximum_event_age_in_seconds = 300
  maximum_retry_attempts       = 2

  destination_config {
    on_failure {
      destination = aws_sqs_queue.undelivered_live_updates.arn
    }
  }
}

resource "aws_sqs_queue" "undelivered_live_updates" {
  name                      = "${local.name_prefix}-undelivered-live-updates"
  message_retention_seconds = 1209600
  sqs_managed_sse_enabled   = true
}

data "aws_iam_policy_document" "undelivered_live_updates" {
  statement {
    sid       = "OnlyThisRule"
    effect    = "Allow"
    actions   = ["sqs:SendMessage"]
    resources = [aws_sqs_queue.undelivered_live_updates.arn]

    principals {
      type        = "Service"
      identifiers = ["events.amazonaws.com"]
    }
    condition {
      test     = "ArnEquals"
      variable = "aws:SourceArn"
      values   = [aws_cloudwatch_event_rule.claim_state_changed.arn]
    }
  }
}

resource "aws_sqs_queue_policy" "undelivered_live_updates" {
  queue_url = aws_sqs_queue.undelivered_live_updates.url
  policy    = data.aws_iam_policy_document.undelivered_live_updates.json
}
