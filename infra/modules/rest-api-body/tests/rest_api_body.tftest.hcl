# Offline: the module has no resources, only a rendered body.

variables {
  document      = file("tests/fixtures/openapi.json")
  function_arn  = "arn:aws:lambda:us-east-1:123456789012:function:api"
  user_pool_arn = "arn:aws:cognito-idp:us-east-1:123456789012:userpool/us-east-1_mock"
  region        = "us-east-1"
}

run "has_the_documents_routes_and_no_others" {
  command = plan

  assert {
    condition = {
      for path, operations in jsondecode(output.json).paths : path => keys(operations)
      } == {
      "/things"            = ["get", "post"]
      "/things/{thing_id}" = ["get"]
    }
    error_message = "Every documented route, and only those, must reach the gateway."
  }

  assert {
    condition     = jsondecode(output.json).paths["/things/{thing_id}"].get.parameters == [{ name = "thing_id", in = "path", required = true, schema = { type = "string" } }]
    error_message = "A path parameter must be declared, and a query or header one left to the function."
  }
}

# A route without the authorizer would be open to the internet.
run "every_route_is_signed_in_and_goes_to_the_function" {
  command = plan

  assert {
    condition = alltrue(flatten([
      for operations in values(jsondecode(output.json).paths) : [
        for operation in values(operations) :
        operation.security == [{ staff = [] }]
        && operation["x-amazon-apigateway-integration"].type == "aws_proxy"
        && operation["x-amazon-apigateway-integration"].uri == "arn:aws:apigateway:us-east-1:lambda:path/2015-03-31/functions/arn:aws:lambda:us-east-1:123456789012:function:api/invocations"
      ]
    ]))
    error_message = "Every route must use the staff authorizer and the one function."
  }

  assert {
    condition     = jsondecode(output.json).components.securitySchemes.staff["x-amazon-apigateway-authorizer"].providerARNs == ["arn:aws:cognito-idp:us-east-1:123456789012:userpool/us-east-1_mock"]
    error_message = "The authorizer must accept this environment's user pool only."
  }
}

# The gateway answers these itself, so the function can't give them their shape.
run "the_gateways_own_errors_are_problem_details" {
  command = plan

  assert {
    condition = alltrue([
      for response in values(jsondecode(output.json)["x-amazon-apigateway-gateway-responses"]) :
      keys(response.responseTemplates) == ["application/problem+json"]
      && keys(jsondecode(response.responseTemplates["application/problem+json"])) == ["detail", "errors", "status", "title", "type"]
      && jsondecode(response.responseTemplates["application/problem+json"]).status == response.statusCode
    ])
    error_message = "Every gateway response must be a problem document that repeats its status."
  }

  assert {
    condition = {
      for name in ["UNAUTHORIZED", "MISSING_AUTHENTICATION_TOKEN", "REQUEST_TOO_LARGE", "THROTTLED", "INTEGRATION_FAILURE", "INTEGRATION_TIMEOUT"] :
      name => "${jsondecode(output.json)["x-amazon-apigateway-gateway-responses"][name].statusCode} ${jsondecode(jsondecode(output.json)["x-amazon-apigateway-gateway-responses"][name].responseTemplates["application/problem+json"]).type}"
      } == {
      UNAUTHORIZED                 = "401 Forbidden"
      MISSING_AUTHENTICATION_TOKEN = "404 NotFound"
      REQUEST_TOO_LARGE            = "413 InvalidInput"
      THROTTLED                    = "429 Unavailable"
      INTEGRATION_FAILURE          = "503 Unavailable"
      INTEGRATION_TIMEOUT          = "504 Unavailable"
    }
    error_message = "Each error must carry the category that tells a client what to do."
  }
}
