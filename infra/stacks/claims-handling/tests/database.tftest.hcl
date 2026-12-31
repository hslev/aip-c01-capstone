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

# Aurora is the dearest thing in the account when it never pauses.
run "the_cluster_pauses_when_idle" {
  command = plan

  assert {
    condition = (
      one(aws_rds_cluster.claims.serverlessv2_scaling_configuration).min_capacity == 0
      && one(aws_rds_cluster.claims.serverlessv2_scaling_configuration).seconds_until_auto_pause == 300
      && one(aws_rds_cluster.claims.serverlessv2_scaling_configuration).max_capacity == 2
    )
    error_message = "The cluster must scale between 0 and 2 ACU and pause after 5 minutes."
  }
}

run "the_cluster_is_reached_through_the_data_api_only" {
  command = plan

  assert {
    condition     = aws_rds_cluster.claims.enable_http_endpoint
    error_message = "Without the Data API nothing can reach the database (ADR 0005)."
  }

  assert {
    condition     = aws_rds_cluster_instance.claims.publicly_accessible != true
    error_message = "The database must have no public endpoint."
  }
}

run "claims_survive_a_mistake" {
  command = plan

  assert {
    condition = (
      aws_rds_cluster.claims.deletion_protection
      && !aws_rds_cluster.claims.skip_final_snapshot
      && aws_rds_cluster.claims.backup_retention_period >= 1
      && aws_rds_cluster.claims.storage_encrypted
    )
    error_message = "Deletion protection, a final snapshot, backups and encryption must be on."
  }

  assert {
    condition     = aws_rds_cluster.claims.manage_master_user_password
    error_message = "RDS must own the password, so it never reaches a variable or the state."
  }
}

run "the_migrator_runs_when_a_migration_changes" {
  command = plan

  assert {
    condition     = aws_lambda_invocation.migrate.triggers["migrations"] == filesha256("../../../backend/claims-handling/core/src/claims_handling/adapters/postgres/migrations/atlas.sum")
    error_message = "The invocation must be keyed on atlas.sum, which covers every migration."
  }

  assert {
    condition     = module.migrator.handler == "claims_handling_pipeline.migrator.handler"
    error_message = "The migrator must run the pipeline deployable's handler."
  }
}

# IAM is the only control on the shared database password.
run "a_function_reaches_this_database_and_no_other" {
  command = plan

  assert {
    condition = toset(flatten([
      for s in data.aws_iam_policy_document.database_access.statement : s.resources
      ])) == toset([
      "arn:aws:rds:us-east-1:123456789012:cluster:claims",
      "arn:aws:secretsmanager:us-east-1:123456789012:secret:claims",
    ])
    error_message = "Database rights must name one cluster and one secret."
  }
}
