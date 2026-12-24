# Turns an API's OpenAPI document into the `body` of an API Gateway REST API: the
# same routes, each behind the Cognito authorizer and sent to one Lambda.
#
# It has no resources, so an integration test can render it without AWS and import
# the very body that gets deployed.
#
# API Gateway's import reads OpenAPI 3.0 and refuses parts of the 3.1 schemas
# (`const`, null in `anyOf`), so the gateway checks only that a body is a JSON
# object. The function validates against the models the document came from.

locals {
  document = jsondecode(var.document)

  integration = {
    type                = "aws_proxy"
    httpMethod          = "POST"
    uri                 = "arn:aws:apigateway:${var.region}:lambda:path/2015-03-31/functions/${var.function_arn}/invocations"
    passthroughBehavior = "when_no_match"
    timeoutInMillis     = var.integration_timeout_ms
  }

  paths = {
    for path, operations in local.document.paths : path => {
      for method, operation in operations : method => merge(
        {
          operationId                       = operation.operationId
          security                          = [{ staff = [] }]
          responses                         = { default = { description = "See the API's OpenAPI document." } }
          "x-amazon-apigateway-integration" = local.integration
        },
        # Only path parameters are declared: the gateway needs them to route.
        { for key in ["parameters"] : key => [
          for p in operation.parameters : { name = p.name, in = "path", required = true, schema = { type = "string" } } if p.in == "path"
        ] if can(operation.parameters) },
        { for key in ["requestBody"] : key => {
          required = true
          content  = { "application/json" = { schema = { "$ref" = "#/components/schemas/JsonObject" } } }
        } if can(operation.requestBody) },
      )
    }
  }

  # What API Gateway answers on its own, before or instead of the function. Listed
  # one by one because the body repeats the status, and a template can't read it.
  # INTEGRATION_FAILURE is Unavailable because it is also the answer when no Lambda
  # concurrency is left, which waiting fixes.
  gateway_problems = {
    UNAUTHORIZED                   = { status = 401, title = "Unauthorized", type = "Forbidden", detail = "Sign in to use this API." }
    ACCESS_DENIED                  = { status = 403, title = "Forbidden", type = "Forbidden", detail = "Your role doesn't allow this." }
    EXPIRED_TOKEN                  = { status = 403, title = "Forbidden", type = "Forbidden", detail = "Sign in again to use this API." }
    INVALID_SIGNATURE              = { status = 403, title = "Forbidden", type = "Forbidden", detail = "Sign in to use this API." }
    INVALID_API_KEY                = { status = 403, title = "Forbidden", type = "Forbidden", detail = "Sign in to use this API." }
    WAF_FILTERED                   = { status = 403, title = "Forbidden", type = "Forbidden", detail = "This request was refused." }
    BAD_REQUEST_BODY               = { status = 400, title = "Bad Request", type = "InvalidInput", detail = "The body must be a JSON object." }
    BAD_REQUEST_PARAMETERS         = { status = 400, title = "Bad Request", type = "InvalidInput", detail = "A required parameter is missing." }
    MISSING_AUTHENTICATION_TOKEN   = { status = 404, title = "Not Found", type = "NotFound", detail = "There is no such route." }
    RESOURCE_NOT_FOUND             = { status = 404, title = "Not Found", type = "NotFound", detail = "There is no such route." }
    REQUEST_TOO_LARGE              = { status = 413, title = "Content Too Large", type = "InvalidInput", detail = "The request is too large." }
    UNSUPPORTED_MEDIA_TYPE         = { status = 415, title = "Unsupported Media Type", type = "InvalidInput", detail = "Send JSON." }
    THROTTLED                      = { status = 429, title = "Too Many Requests", type = "Unavailable", detail = "Too many requests at once. Try again in a few seconds." }
    QUOTA_EXCEEDED                 = { status = 429, title = "Too Many Requests", type = "Unavailable", detail = "Too many requests. Try again later." }
    INTEGRATION_FAILURE            = { status = 503, title = "Service Unavailable", type = "Unavailable", detail = "The service is busy. Try again in a few seconds." }
    INTEGRATION_TIMEOUT            = { status = 504, title = "Gateway Timeout", type = "Unavailable", detail = "The service took too long. Try again in a few seconds." }
    API_CONFIGURATION_ERROR        = { status = 500, title = "Internal Server Error", type = "about:blank", detail = "Something went wrong." }
    AUTHORIZER_CONFIGURATION_ERROR = { status = 500, title = "Internal Server Error", type = "about:blank", detail = "Something went wrong." }
    AUTHORIZER_FAILURE             = { status = 500, title = "Internal Server Error", type = "about:blank", detail = "Something went wrong." }
    DEFAULT_4XX                    = { status = 400, title = "Bad Request", type = "InvalidInput", detail = "The request can't be accepted." }
    DEFAULT_5XX                    = { status = 500, title = "Internal Server Error", type = "about:blank", detail = "Something went wrong." }
  }

  body = {
    openapi = "3.0.1"
    info    = { title = local.document.info.title, version = local.document.info.version }
    paths   = local.paths
    components = {
      schemas = { JsonObject = { type = "object" } }
      securitySchemes = {
        staff = {
          type                           = "apiKey"
          name                           = "Authorization"
          in                             = "header"
          "x-amazon-apigateway-authtype" = "cognito_user_pools"
          "x-amazon-apigateway-authorizer" = {
            type         = "cognito_user_pools"
            providerARNs = [var.user_pool_arn]
          }
        }
      }
    }
    "x-amazon-apigateway-request-validators" = {
      body = { validateRequestBody = true, validateRequestParameters = false }
    }
    "x-amazon-apigateway-request-validator" = "body"
    "x-amazon-apigateway-gateway-responses" = {
      for name, problem in local.gateway_problems : name => {
        statusCode = problem.status
        responseParameters = {
          "gatewayresponse.header.Content-Type"  = "'application/problem+json'"
          "gatewayresponse.header.Cache-Control" = "'no-store'"
        }
        # API Gateway sends the template's key as the Content-Type and ignores the
        # header above it; Floci does the reverse, so both say the same.
        responseTemplates = { "application/problem+json" = jsonencode(merge(problem, { errors = [] })) }
      }
    }
  }
}
