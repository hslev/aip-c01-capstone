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
# CI's rights (stacks/bootstrap/ci_stack_policies.tf) name these resources, and
# bootstrap's tests hold the same literals. A new name needs bootstrap applied first.
run "ci_has_rights_for_these_names" {
  command = plan

  assert {
    condition     = aws_rds_cluster.claims.cluster_identifier == "aip-c01-capstone-dev-claims-handling"
    error_message = "CI may manage only the cluster of this name."
  }

  assert {
    condition     = startswith(aws_rds_cluster_instance.claims.identifier, "aip-c01-capstone-dev-claims-handling-")
    error_message = "CI may manage only instances whose name starts so."
  }

  assert {
    condition     = module.migrator.function_name == "aip-c01-capstone-dev-claims-handling-migrator"
    error_message = "CI may invoke only the migrator of this name."
  }

  assert {
    condition     = module.index_policy.function_name == "aip-c01-capstone-dev-claims-handling-index-policy"
    error_message = "CI may invoke only the ingestion of this name."
  }

  assert {
    condition     = aws_secretsmanager_secret.policy_index.name == "aip-c01-capstone-dev-claims-handling-policy-index"
    error_message = "CI may manage only the secret of this name."
  }

  assert {
    condition     = aws_s3_bucket.agent.bucket == "aip-c01-capstone-dev-claims-handling-agent-123456789012"
    error_message = "CI may manage only the agent bucket of this name."
  }

  assert {
    condition     = aws_iam_role.knowledge_base.name == "aip-c01-capstone-dev-claims-handling-knowledge-base"
    error_message = "CI may give Bedrock only the role of this name."
  }

  assert {
    condition = (
      module.agent_gateway.gateway_name == "aip-c01-capstone-dev-claims-handling-agent"
      && module.agent_gateway.policy_engine_name == "aip_c01_capstone_dev_claims_handling_agent"
      && module.agent_gateway.role_name == "aip-c01-capstone-dev-claims-handling-agent-gateway"
    )
    error_message = "CI may manage only the agent's Gateway and policy engine of these names, and hand over this role."
  }

  assert {
    condition     = aws_iam_role.agent.name == "aip-c01-capstone-dev-claims-handling-agent"
    error_message = "The CI test role may become only the agent of this name."
  }

  assert {
    condition     = aws_s3_bucket.intake.bucket_prefix == "aip-c01-capstone-dev-claims-intake-"
    error_message = "CI may manage only an intake bucket whose name starts so."
  }
}
