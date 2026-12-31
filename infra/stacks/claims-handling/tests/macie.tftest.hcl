# Offline: what Macie looks for in the intake bucket, and which findings reach the
# operator (#105, #120). Expected values come from the ticket and Macie's documented
# event, not from the stack's locals.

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

run "macie_knows_our_policy_numbers" {
  command = plan

  assert {
    condition     = aws_macie2_custom_data_identifier.policy_number.regex == "[A-Z]{2}\\d{8}"
    error_message = "Two letters and eight digits, like FL10000001, is no format Macie knows by itself."
  }
}

# The originals and the extraction output are full of personal data on purpose.
run "personal_data_is_reported_only_when_it_is_in_a_redacted_copy" {
  command = plan

  assert {
    condition = jsondecode(aws_cloudwatch_event_rule.macie_finding["redacted-copy"].event_pattern) == {
      source      = ["aws.macie"]
      detail-type = ["Macie Finding"]
      detail = {
        category = ["CLASSIFICATION"]
        resourcesAffected = {
          s3Bucket = { name = ["mock-intake"] }
          s3Object = { key = [{ prefix = "redacted/" }] }
        }
      }
    }
    error_message = "Only a sensitive-data finding on a redacted copy may send an email."
  }
}

run "any_policy_finding_on_the_intake_bucket_is_reported" {
  command = plan

  assert {
    condition = jsondecode(aws_cloudwatch_event_rule.macie_finding["intake-bucket"].event_pattern) == {
      source      = ["aws.macie"]
      detail-type = ["Macie Finding"]
      detail = {
        category          = ["POLICY"]
        resourcesAffected = { s3Bucket = { name = ["mock-intake"] } }
      }
    }
    error_message = "A finding that the bucket is public or shared must be reported, and no other bucket's."
  }
}

# The whole event has the account id, IP addresses and who did it.
run "the_email_has_only_type_severity_and_object_key" {
  command = plan

  assert {
    condition = alltrue([
      for target in aws_cloudwatch_event_target.macie_finding :
      target.arn == "arn:aws:sns:us-east-1:123456789012:aip-c01-capstone-dev-ops-alarm"
      && target.input == null && target.input_path == null
    ])
    error_message = "Findings go to ops-alarm; anything sent to budget-alarm would fire the kill switch."
  }

  assert {
    condition = (
      toset(values(one(aws_cloudwatch_event_target.macie_finding["redacted-copy"].input_transformer).input_paths))
      == toset(["$.detail.type", "$.detail.severity.description", "$.detail.resourcesAffected.s3Object.key"])
      && toset(values(one(aws_cloudwatch_event_target.macie_finding["intake-bucket"].input_transformer).input_paths))
      == toset(["$.detail.type", "$.detail.severity.description"])
    )
    error_message = "An email may carry a finding's type, severity and object key, and nothing else."
  }

  # EventBridge sends one string to SNS only if the template is one quoted JSON string.
  assert {
    condition = alltrue([
      for target in aws_cloudwatch_event_target.macie_finding :
      can(tostring(jsondecode(one(target.input_transformer).input_template)))
    ])
    error_message = "The template must be a JSON string, or the finding is never delivered."
  }
}

run "the_rules_may_only_publish_to_ops_alarm" {
  command = plan

  assert {
    condition = {
      for s in data.aws_iam_policy_document.macie_finding.statement : s.sid => { actions = s.actions, resources = s.resources }
      } == {
      Publish = {
        actions   = toset(["sns:Publish"])
        resources = toset(["arn:aws:sns:us-east-1:123456789012:aip-c01-capstone-dev-ops-alarm"])
      }
      EncryptForTheTopic = {
        actions   = toset(["kms:Decrypt", "kms:GenerateDataKey*"])
        resources = toset(["arn:aws:kms:us-east-1:123456789012:key/*"])
      }
    }
    error_message = "The role sends to the topic and does nothing else."
  }

  # Without the key a finding matches its rule and the email silently never leaves.
  assert {
    condition = anytrue([
      for s in data.aws_iam_policy_document.macie_finding.statement :
      one(s.condition).variable == "kms:ViaService" && one(s.condition).values == tolist(["sns.us-east-1.amazonaws.com"])
      if s.sid == "EncryptForTheTopic"
    ])
    error_message = "The role may use a key only for what SNS encrypts."
  }

  assert {
    condition = alltrue([
      for target in aws_cloudwatch_event_target.macie_finding : target.role_arn == aws_iam_role.macie_finding.arn
    ])
    error_message = "The topic's own policy lets only CloudWatch publish, so the rules need their role."
  }
}
