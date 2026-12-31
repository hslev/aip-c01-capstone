# Offline: the python-lambda concept, planned against a mocked AWS provider.
# Expected values come from #37 / #42 (30-day logs, zip from the build task).

mock_provider "aws" {
  # aws_iam_role_policy validates its JSON at plan; a mocked random string
  # fails that. Assertions read the documents' statements, not this JSON.
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{}" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/aip-c01-capstone-dev-example" }
  }
  mock_resource "aws_cloudwatch_log_group" {
    defaults = { arn = "arn:aws:logs:us-east-1:123456789012:log-group:/aws/lambda/aip-c01-capstone-dev-example" }
  }
}

variables {
  name     = "aip-c01-capstone-dev-example"
  handler  = "example.entrypoints.handler.handler"
  artifact = { filename = "dist/example.zip", source_code_hash = "c3RhbmQtaW4=" }
  environment_variables = {
    EXAMPLE_SETTING = "value"
  }
  policy_json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}"
}

run "function_runs_the_given_zip_on_python_3_14_arm64" {
  command = plan

  assert {
    condition = (
      aws_lambda_function.this.function_name == "aip-c01-capstone-dev-example"
      && aws_lambda_function.this.filename == "dist/example.zip"
      && aws_lambda_function.this.source_code_hash == "c3RhbmQtaW4="
      && aws_lambda_function.this.handler == "example.entrypoints.handler.handler"
      && aws_lambda_function.this.runtime == "python3.14"
      && aws_lambda_function.this.architectures == tolist(["arm64"])
      && aws_lambda_function.this.package_type == "Zip"
    )
    error_message = "The function must run the given zip and handler on python3.14/arm64 (#37, #55)."
  }

  assert {
    condition     = one(aws_lambda_function.this.environment).variables["EXAMPLE_SETTING"] == "value"
    error_message = "The function must receive the given environment variables."
  }
}

run "function_logs_to_its_own_30_day_log_group" {
  command = plan

  assert {
    condition = (
      aws_cloudwatch_log_group.this.name == "/aws/lambda/aip-c01-capstone-dev-example"
      && aws_cloudwatch_log_group.this.retention_in_days == 30
      && one(aws_lambda_function.this.logging_config).log_group == aws_cloudwatch_log_group.this.name
    )
    error_message = "The function must log to /aws/lambda/<name>, kept 30 days."
  }

  assert {
    condition = anytrue([
      for s in data.aws_iam_policy_document.logs.statement :
      s.effect == "Allow"
      && s.actions == toset(["logs:CreateLogStream", "logs:PutLogEvents"])
      && s.resources == toset(["arn:aws:logs:us-east-1:123456789012:log-group:/aws/lambda/aip-c01-capstone-dev-example:*"])
    ])
    error_message = "The role may write log events only to the function's own log group."
  }
}

run "function_role_is_its_own_and_carries_the_given_policy" {
  command = plan

  assert {
    condition = [
      for s in data.aws_iam_policy_document.assume.statement :
      { actions = s.actions, principals = [for p in s.principals : { type = p.type, identifiers = p.identifiers }] }
      ] == [
      { actions = toset(["sts:AssumeRole"]), principals = [{ type = "Service", identifiers = toset(["lambda.amazonaws.com"]) }] }
    ]
    error_message = "Only Lambda may assume the function's role."
  }

  assert {
    condition = (
      aws_iam_role.this.name == "aip-c01-capstone-dev-example"
      && aws_iam_role_policy.function.role == aws_iam_role.this.name
      && aws_iam_role_policy.function.policy == "{\"Version\":\"2012-10-17\",\"Statement\":[]}"
      && aws_lambda_function.this.role == aws_iam_role.this.arn
    )
    error_message = "The function must run as its own role, which carries the caller's scoped policy."
  }
}

run "a_caller_can_name_roles_that_may_assume_the_functions_role" {
  command = plan

  variables {
    assumable_by = [
      "arn:aws:iam::123456789012:role/tester",
      "arn:aws:iam::123456789012:role/aws-reserved/sso.amazonaws.com/*AWSReservedSSO_Admin_*",
    ]
  }

  assert {
    condition = [
      for s in data.aws_iam_policy_document.assume.statement : {
        principals = flatten([for p in s.principals : tolist(p.identifiers)])
        conditions = [for c in s.condition : { test = c.test, variable = c.variable, values = tolist(c.values) }]
      } if s.sid == "RunItsCodeElsewhere"
      ] == [{
        principals = ["arn:aws:iam::123456789012:root"]
        conditions = [{
          test     = "ArnLike"
          variable = "aws:PrincipalArn"
          values = tolist([
            "arn:aws:iam::123456789012:role/tester",
            "arn:aws:iam::123456789012:role/aws-reserved/sso.amazonaws.com/*AWSReservedSSO_Admin_*",
          ])
        }]
    }]
    error_message = "Besides Lambda, only the named roles may assume the function's role."
  }
}

run "a_pattern_for_every_role_is_refused" {
  command = plan

  variables {
    assumable_by = ["arn:aws:iam::123456789012:role/*"]
  }

  expect_failures = [var.assumable_by]
}

run "log_retention_stays_30_days_whatever_the_caller_asks" {
  command = plan

  # #42: 30-day logs are a project rule, not a per-function choice.
  variables {
    settings = { log_retention_days = 1 }
  }

  assert {
    condition     = aws_cloudwatch_log_group.this.retention_in_days == 30
    error_message = "Callers must not be able to change the 30-day log retention."
  }
}

run "every_function_is_traced_and_writes_nothing_but_traces" {
  command = plan

  assert {
    condition = (
      one(aws_lambda_function.this.tracing_config).mode == "Active"
      && aws_lambda_function.this.layers == tolist(["arn:aws:lambda:us-east-1:615299751070:layer:AWSOpenTelemetryDistroPython:35"])
      && one(aws_lambda_function.this.environment).variables["AWS_LAMBDA_EXEC_WRAPPER"] == "/opt/otel-instrument"
      && one(aws_lambda_function.this.environment).variables["OTEL_AWS_APPLICATION_SIGNALS_ENABLED"] == "false"
    )
    error_message = "Tracing must be on without asking, through AWS's layer and without Application Signals."
  }

  assert {
    condition = (
      aws_iam_role_policy.tracing.role == aws_iam_role.this.name
      && one(data.aws_iam_policy_document.tracing.statement).actions == toset(["xray:PutTelemetryRecords", "xray:PutTraceSegments"])
    )
    error_message = "The layer may write traces and nothing else."
  }
}

# The Lambda instrumentation writes the real path and query string into http.target.
run "no_caller_can_put_real_paths_back_into_traces" {
  command = plan

  variables {
    environment_variables = { AWS_REDACT_SPAN_ATTRIBUTES = "" }
  }

  assert {
    condition = length(setsubtract(
      ["http.target", "http.url", "http.user_agent", "url.*", "exception.message", "exception.stacktrace"],
      split(",", one(aws_lambda_function.this.environment).variables["AWS_REDACT_SPAN_ATTRIBUTES"]),
    )) == 0
    error_message = "Paths, query strings and exception texts must be emptied in every span."
  }
}

run "a_function_can_opt_out" {
  command = plan

  variables {
    tracing = false
  }

  assert {
    condition = (
      length(coalesce(aws_lambda_function.this.layers, [])) == 0
      && one(aws_lambda_function.this.tracing_config).mode == "PassThrough"
      && one(aws_lambda_function.this.environment).variables == tomap({ EXAMPLE_SETTING = "value" })
      && aws_iam_role_policy.tracing == null
    )
    error_message = "Without tracing the function must get no layer, no wrapper and no X-Ray rights."
  }
}
