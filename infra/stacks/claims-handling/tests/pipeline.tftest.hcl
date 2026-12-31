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

# A Policyholder's documents.
run "the_intake_bucket_is_private_and_keeps_versions" {
  command = plan

  assert {
    condition = (
      aws_s3_bucket_public_access_block.intake.block_public_acls
      && aws_s3_bucket_public_access_block.intake.block_public_policy
      && aws_s3_bucket_public_access_block.intake.ignore_public_acls
      && aws_s3_bucket_public_access_block.intake.restrict_public_buckets
    )
    error_message = "Nothing in the intake bucket may ever be public."
  }

  assert {
    condition     = one(aws_s3_bucket_versioning.intake.versioning_configuration).status == "Enabled"
    error_message = "A run reads the version its event named, so versions must be kept."
  }

  assert {
    condition     = one(data.aws_iam_policy_document.intake_bucket.statement).effect == "Deny"
    error_message = "The bucket policy must only refuse requests without TLS, never allow any."
  }
}

# The spec keeps the extraction output: reading a document again would cost again.
run "only_old_versions_expire" {
  command = plan

  assert {
    condition = alltrue([
      for rule in aws_s3_bucket_lifecycle_configuration.intake.rule : length(rule.expiration) == 0
    ])
    error_message = "No lifecycle rule may expire a current object of the intake bucket."
  }

  assert {
    condition = anytrue([
      for rule in aws_s3_bucket_lifecycle_configuration.intake.rule :
      try(one(rule.noncurrent_version_expiration).noncurrent_days, 0) == 30
    ])
    error_message = "What was replaced or deleted must be gone for good after 30 days."
  }
}

# The site's CSP and every upload grant show the bucket's name to a browser.
run "the_buckets_name_does_not_give_the_account_away" {
  command = plan

  assert {
    condition     = aws_s3_bucket.intake.bucket_prefix == "aip-c01-capstone-dev-claims-intake-"
    error_message = "The provider must make the name, from a prefix without the account id."
  }

  assert {
    condition = alltrue([
      for parameter in aws_ssm_parameter.contract : !strcontains(parameter.insecure_value, var.aws_account_id)
    ])
    error_message = "What this stack publishes ends up on the site, so it must not hold the account id."
  }
}

# The dearest mistake here: BDA's output starting a run, which writes output.
run "only_an_upload_starts_a_run" {
  command = plan

  assert {
    condition = jsonencode(jsondecode(aws_cloudwatch_event_rule.document_uploaded.event_pattern).detail) == jsonencode({
      bucket = { name = ["mock-intake"] }
      object = { key = [{ prefix = "claims/" }] }
    })
    error_message = "The rule must match the claims/ prefix of the intake bucket and nothing else."
  }

  assert {
    condition     = aws_s3_bucket_notification.intake.eventbridge
    error_message = "Without EventBridge notifications no upload ever starts a run."
  }

  assert {
    condition = alltrue(flatten([
      for s in data.aws_iam_policy_document.start_extraction.statement : [
        for resource in s.resources : resource == "arn:aws:s3:::intake/extraction/*"
      ] if contains(s.actions, "s3:PutObject")
    ]))
    error_message = "A job may write under extraction/ only."
  }
}

run "an_event_that_cannot_be_delivered_is_kept" {
  command = plan

  assert {
    condition     = one(aws_cloudwatch_event_target.proof_of_loss.dead_letter_config).arn == "arn:aws:sqs:us-east-1:123456789012:mock"
    error_message = "The target must have the dead-letter queue."
  }

  assert {
    condition     = one(one(data.aws_iam_policy_document.undelivered_uploads.statement).condition).values == tolist(["arn:aws:events:us-east-1:123456789012:rule/mock"])
    error_message = "Only this rule may write to the queue."
  }

  assert {
    condition     = aws_sqs_queue.undelivered_uploads.message_retention_seconds == 1209600
    error_message = "An undelivered event must stay for two weeks."
  }
}

run "each_step_has_its_own_function_and_role" {
  command = plan

  assert {
    condition = { for name, step in module.step : name => step.handler } == {
      receive_upload    = "claims_handling_pipeline.receive_upload.handler"
      start_extraction  = "claims_handling_pipeline.start_extraction.handler"
      check_extraction  = "claims_handling_pipeline.check_extraction.handler"
      redact_document   = "claims_handling_pipeline.redact_document.handler"
      record_extraction = "claims_handling_pipeline.record_extraction.handler"
    }
    error_message = "Every step must run its own handler."
  }

  assert {
    condition     = length(distinct([for step in module.step : step.role_name])) == 5
    error_message = "Every step must have a role of its own."
  }

  assert {
    condition = toset(flatten([for s in data.aws_iam_policy_document.start_extraction.statement : s.actions])) == toset([
      "s3:GetObject", "s3:GetObjectVersion", "s3:PutObject", "s3:ListBucket", "bedrock:InvokeDataAutomationAsync",
    ])
    error_message = "Starting a job needs the document, the output prefix and BDA, and no database."
  }

  assert {
    condition = toset(flatten([
      for s in data.aws_iam_policy_document.start_extraction.statement : s.resources if s.sid == "StartExtractionJobs"
      ])) == toset([
      "arn:aws:bedrock:us-east-1:123456789012:data-automation-project/mock",
      "arn:aws:bedrock:us-east-1:123456789012:data-automation-invocation/*",
      "arn:aws:bedrock:us-east-1:123456789012:data-automation-profile/us.data-automation-v1",
      "arn:aws:bedrock:us-east-2:123456789012:data-automation-profile/us.data-automation-v1",
      "arn:aws:bedrock:us-west-1:123456789012:data-automation-profile/us.data-automation-v1",
      "arn:aws:bedrock:us-west-2:123456789012:data-automation-profile/us.data-automation-v1",
    ])
    error_message = "Starting a job needs our project, the profile in each of its Regions and the job it makes, and nothing else."
  }

  assert {
    condition     = one(data.aws_iam_policy_document.check_extraction.statement).actions == toset(["bedrock:GetDataAutomationStatus"])
    error_message = "Checking a job may read its status and nothing else."
  }

  assert {
    condition = { for s in data.aws_iam_policy_document.record_extraction.statement : one(s.actions) => one(s.resources) } == {
      "s3:GetObject"           = "arn:aws:s3:::intake/extraction/*"
      "states:SendTaskSuccess" = "arn:aws:states:us-east-1:123456789012:stateMachine:aip-c01-capstone-dev-claims-handling-proof-of-loss"
      "events:PutEvents"       = "arn:aws:events:us-east-1:123456789012:event-bus/default"
    }
    error_message = "Besides the database, recording may read the extraction output, end its own run and announce a state."
  }

  assert {
    condition = { for s in data.aws_iam_policy_document.receive_upload.statement : one(s.actions) => one(s.resources) } == {
      "events:PutEvents" = "arn:aws:events:us-east-1:123456789012:event-bus/default"
    }
    error_message = "Besides the database, receiving may announce a state and nothing else."
  }

  assert {
    condition = { for s in data.aws_iam_policy_document.redact_document.statement : one(s.actions) => one(s.resources) } == {
      "s3:GetObject"                 = "arn:aws:s3:::intake/extraction/*"
      "s3:PutObject"                 = "arn:aws:s3:::intake/redacted/*"
      "comprehend:DetectPiiEntities" = "*"
    }
    error_message = "Redacting may read the extraction output, write redacted copies and call Comprehend, and no database."
  }

  assert {
    condition = alltrue(flatten([
      for document in [
        data.aws_iam_policy_document.database_access,
        data.aws_iam_policy_document.start_extraction,
        data.aws_iam_policy_document.check_extraction,
        data.aws_iam_policy_document.record_extraction,
        data.aws_iam_policy_document.state_machine,
        data.aws_iam_policy_document.api,
        data.aws_iam_policy_document.sweeper,
      ] : [for s in document.statement : [for action in s.actions : !startswith(action, "comprehend:")]]
    ]))
    error_message = "Only the redaction step may call Comprehend."
  }

  # The roles name it by hand.
  assert {
    condition     = endswith(local.state_machine_arn, ":${aws_sfn_state_machine.proof_of_loss.name}")
    error_message = "The hand-made ARN must be the state machine's."
  }
}

run "a_superseded_run_ends_well" {
  command = plan

  # The API fails the waiting state with this error, whichever of the two it is.
  assert {
    condition = alltrue([
      for name in ["RecordExtraction", "RecordFailure"] :
      jsondecode(aws_sfn_state_machine.proof_of_loss.definition).States[name].Catch[0].ErrorEquals == ["Conflict"]
      && jsondecode(aws_sfn_state_machine.proof_of_loss.definition).States[name].Catch[0].Next == "Superseded"
    ])
    error_message = "A replaced document must not count as a failed run, or be recorded as one that couldn't be read."
  }

  assert {
    condition     = jsondecode(aws_sfn_state_machine.proof_of_loss.definition).States.Superseded.Type == "Succeed"
    error_message = "Replacing a document is a success."
  }
}

run "every_failed_extraction_reaches_review" {
  command = plan

  assert {
    condition = alltrue([
      for name in ["StartExtraction", "CheckExtraction", "RecordExtraction"] :
      contains([
        for rule in jsondecode(aws_sfn_state_machine.proof_of_loss.definition).States[name].Catch : rule.Next if rule.ErrorEquals == ["States.ALL"]
      ], "RecordFailure")
    ])
    error_message = "Whatever goes wrong while a document is read, the Claim must reach its Review."
  }

  assert {
    condition     = !contains(keys(jsondecode(aws_sfn_state_machine.proof_of_loss.definition)), "TimeoutSeconds")
    error_message = "A run waits for a person, so it must have no time limit of its own."
  }

  assert {
    condition = alltrue([
      for name in ["RecordExtraction", "RecordFailure"] :
      endswith(jsondecode(aws_sfn_state_machine.proof_of_loss.definition).States[name].Resource, ".waitForTaskToken")
    ])
    error_message = "Both ways into Awaiting Review must wait for the Review."
  }
}

run "a_failed_redaction_costs_the_claim_nothing" {
  command = plan

  assert {
    condition = jsondecode(aws_sfn_state_machine.proof_of_loss.definition).States.RedactDocument.Catch == [{
      ErrorEquals = ["States.ALL"]
      Output      = { results_key = "{% $states.input.results_key %}", redaction = null }
      Next        = "RecordExtraction"
    }]
    error_message = "Whatever goes wrong while a document is redacted, its fields must be recorded, and that there is no copy."
  }

  assert {
    condition     = jsondecode(aws_sfn_state_machine.proof_of_loss.definition).States.IsExtracted.Choices[0].Next == "RedactDocument"
    error_message = "Every document that was read must be redacted."
  }
}

run "a_run_waits_for_a_person_and_logs_no_data" {
  command = plan

  assert {
    condition     = aws_sfn_state_machine.proof_of_loss.type == "STANDARD"
    error_message = "A run must happen once and can take months: Standard, not Express."
  }

  assert {
    condition = (
      one(aws_sfn_state_machine.proof_of_loss.logging_configuration).level == "ERROR"
      && !one(aws_sfn_state_machine.proof_of_loss.logging_configuration).include_execution_data
    )
    error_message = "The state machine must log errors only, without their data."
  }
}

run "every_function_of_the_deployable_starts" {
  command = plan

  # One Settings class reads all of them, so a function without one fails at init.
  assert {
    condition = alltrue([
      for environment in concat([module.migrator.environment_variables, module.sweeper.environment_variables], [for step in module.step : step.environment_variables]) :
      length(setsubtract([
        "CLAIMS_HANDLING_INTAKE_BUCKET",
        "CLAIMS_HANDLING_DATA_AUTOMATION_PROJECT_ARN",
        "CLAIMS_HANDLING_DATA_AUTOMATION_PROFILE_ARN",
        "CLAIMS_HANDLING_PAGE_LIMIT",
        "CLAIMS_HANDLING_USER_POOL_ID",
        "CLAIMS_HANDLING_POLICY_INDEX_SECRET_ARN",
      ], keys(environment))) == 0
    ])
    error_message = "The migrator, the sweeper and every step must get every pipeline setting."
  }

  assert {
    condition     = module.step["start_extraction"].environment_variables["CLAIMS_HANDLING_PAGE_LIMIT"] == "5"
    error_message = "The page limit must be 5 unless a variable says otherwise."
  }

  assert {
    condition = alltrue([
      for step in module.step : step.environment_variables["CLAIMS_HANDLING_MIGRATIONS"] == aws_lambda_invocation.migrate.triggers["migrations"]
    ])
    error_message = "A step must depend on the migration run, or new code could meet an old schema."
  }
}
