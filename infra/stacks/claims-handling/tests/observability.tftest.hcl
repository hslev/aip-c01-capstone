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
# Any message to budget-alarm fires the kill switch, which stops every function.
run "every_alarm_emails_the_operator_and_never_fires_the_kill_switch" {
  command = plan

  assert {
    condition = alltrue([
      for alarm in aws_cloudwatch_metric_alarm.this :
      alarm.alarm_actions == toset(["arn:aws:sns:us-east-1:123456789012:aip-c01-capstone-dev-ops-alarm"])
      && length(coalesce(alarm.ok_actions, [])) == 0
      && length(coalesce(alarm.insufficient_data_actions, [])) == 0
    ])
    error_message = "An alarm must notify the ops-alarm topic only, and only when it goes off."
  }

  assert {
    condition     = alltrue([for alarm in aws_cloudwatch_metric_alarm.this : alarm.treat_missing_data == "notBreaching"])
    error_message = "No data means that nothing ran, which is healthy."
  }

  assert {
    condition     = alltrue([for alarm in aws_cloudwatch_metric_alarm.this : startswith(alarm.alarm_name, "aip-c01-capstone-dev-")])
    error_message = "The topic takes messages only from alarms whose name starts so."
  }
}

run "the_agreed_alarms_exist_and_say_what_to_do_first" {
  command = plan

  assert {
    condition = { for name, alarm in aws_cloudwatch_metric_alarm.this : name => split(":", split(",", alarm.alarm_description)[0])[0] } == {
      pipeline-run-failed      = "Fix the cause"
      upload-event-undelivered = "Fix why delivery failed"
      review-signal-failed     = "Stop the orphaned run"
      live-update-undelivered  = "Check the notifier's logs for 'notifier failed'"
      unexpected-api-error     = "Search the API's logs for error_category about"
      api-failing              = "Check Aurora"
    }
    error_message = "Each description must start with its first action."
  }

  # Spec, change 1: an event whose run failed is never in this queue.
  assert {
    condition = (
      strcontains(aws_cloudwatch_metric_alarm.this["upload-event-undelivered"].alarm_description, "send the event again")
      && strcontains(aws_cloudwatch_metric_alarm.this["upload-event-undelivered"].alarm_description, "only events that were never delivered")
    )
    error_message = "The queue holds only undelivered events, so the answer is to send them again, not to redrive a run."
  }

  assert {
    condition = {
      for name, alarm in aws_cloudwatch_metric_alarm.this : name => {
        metrics = toset(flatten([for q in alarm.metric_query : [for m in q.metric : "${m.namespace}/${m.metric_name}"]]))
        at      = alarm.threshold
        periods = alarm.evaluation_periods
      }
      } == {
      pipeline-run-failed      = { metrics = toset(["AWS/States/ExecutionsFailed", "AWS/States/ExecutionsTimedOut"]), at = 1, periods = 1 }
      upload-event-undelivered = { metrics = toset(["AWS/SQS/ApproximateNumberOfMessagesVisible"]), at = 1, periods = 1 }
      live-update-undelivered  = { metrics = toset(["AWS/SQS/ApproximateNumberOfMessagesVisible"]), at = 1, periods = 1 }
      review-signal-failed     = { metrics = toset(["ClaimsHandling/ReviewSignalsFailed"]), at = 1, periods = 1 }
      unexpected-api-error     = { metrics = toset(["ClaimsHandling/UnexpectedErrors"]), at = 1, periods = 1 }
      api-failing              = { metrics = toset(["AWS/ApiGateway/5XXError"]), at = 5, periods = 2 }
    }
    error_message = "The alarms must watch what #105 decided."
  }
}

run "every_function_and_the_state_machine_are_traced" {
  command = plan

  assert {
    condition = alltrue([
      for mode in concat([module.api.tracing_mode, module.migrator.tracing_mode, module.sweeper.tracing_mode, module.search_policy.tracing_mode, module.index_policy.tracing_mode], [for step in module.step : step.tracing_mode], [for function in module.live : function.tracing_mode]) :
      mode == "Active"
    ])
    error_message = "Only cost-guard may opt out of tracing."
  }

  assert {
    condition     = one(aws_sfn_state_machine.proof_of_loss.tracing_configuration).enabled
    error_message = "A run is one trace only when the state machine starts it."
  }

  assert {
    condition = anytrue([
      for s in data.aws_iam_policy_document.state_machine.statement : contains(s.actions, "xray:PutTraceSegments")
    ])
    error_message = "Without the right the state machine drops its traces silently."
  }
}

# The names are typed twice, in the code and here, and a wrong one is an empty graph
# or an alarm that never goes off.
run "alarms_and_dashboard_use_the_names_the_code_writes" {
  command = plan

  assert {
    condition = length(setsubtract(
      toset(flatten([
        for widget in jsondecode(aws_cloudwatch_dashboard.this.dashboard_body).widgets : [
          for metric in try(widget.properties.metrics, []) : metric[1] if metric[0] == "ClaimsHandling"
        ] if widget.type == "metric"
      ])),
      toset(flatten(regexall("(?m)^    [A-Z_]+ = \"([A-Za-z]+)\"", file("../../../backend/claims-handling/core/src/claims_handling/adapters/metrics.py")))),
    )) == 0
    error_message = "The dashboard shows a metric that claims_handling.adapters.Metric doesn't have."
  }

  # Both are read from the code, which must be readable for the check above to mean much.
  assert {
    condition = (
      strcontains(file("../../../backend/claims-handling/core/src/claims_handling/adapters/metrics.py"), "UNEXPECTED_ERRORS = \"UnexpectedErrors\"")
      && strcontains(file("../../../backend/claims-handling/api/src/claims_handling_api/telemetry.py"), "SERVICE = \"claims-handling-api\"")
      && strcontains(file("../../../backend/claims-handling/pipeline/src/claims_handling_pipeline/telemetry.py"), "SERVICE = \"claims-handling-pipeline\"")
      && strcontains(file("../../../backend/claims-handling/live/src/claims_handling_live/telemetry.py"), "SERVICE = \"claims-handling-live\"")
      && strcontains(file("../../../backend/claims-handling/core/src/claims_handling/adapters/metrics.py"), "REVIEW_SIGNALS_FAILED = \"ReviewSignalsFailed\"")
      && one(one(aws_cloudwatch_metric_alarm.this["review-signal-failed"].metric_query).metric).dimensions == tomap({ service = "claims-handling-api" })
      && one(one(aws_cloudwatch_metric_alarm.this["unexpected-api-error"].metric_query).metric).dimensions == tomap({ service = "claims-handling-api" })
    )
    error_message = "The alarms on the API's own metrics must name the metric and the service as the API writes them."
  }
}

run "the_dashboard_has_every_row_and_stays_free" {
  command = plan

  assert {
    condition = [
      for widget in jsondecode(aws_cloudwatch_dashboard.this.dashboard_body).widgets : widget.properties.markdown
      if widget.type == "text" && widget.height == 1
    ] == ["## Health", "## Pipeline", "## Review and redaction", "## Cost", "## API and WebSocket"]
    error_message = "The five rows must be there, also those a later slice fills."
  }

  assert {
    condition = length(flatten([
      for widget in jsondecode(aws_cloudwatch_dashboard.this.dashboard_body).widgets : [for metric in try(widget.properties.metrics, []) : "metric"]
    ])) <= 50
    error_message = "A dashboard of more than 50 metrics costs $3 a month."
  }
}
