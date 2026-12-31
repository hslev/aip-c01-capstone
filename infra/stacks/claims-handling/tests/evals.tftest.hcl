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

override_resource {
  target = aws_s3_bucket.agent
  values = { arn = "arn:aws:s3:::agent" }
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

# What the evals need (#173). Expected values come from the ticket and from AWS's docs on
# the service role of an evaluation job.

run "only_the_ci_test_role_and_the_owner_may_search_as_the_function" {
  command = plan

  assert {
    condition = local.eval_role_arns == [
      "arn:aws:iam::123456789012:role/aip-c01-capstone-dev-ci-test-runner",
      "arn:aws:iam::123456789012:role/aws-reserved/sso.amazonaws.com/*AWSReservedSSO_AdministratorAccess_*",
    ]
    error_message = "Evals run as these two roles, and as no others."
  }

  # The module's own tests hold what it makes of the list.
  assert {
    condition     = module.search_policy.assumable_by == tolist(local.eval_role_arns)
    error_message = "They must be able to search with the function's own rights."
  }

  assert {
    condition     = module.search_policy.role_name == "aip-c01-capstone-dev-claims-handling-search-policy"
    error_message = "The CI test role may become only the search of this name."
  }

  assert {
    condition = alltrue([
      for function in concat(
        [module.api, module.index_policy, module.migrator, module.sweeper],
        values(module.live),
        values(module.step),
      ) : length(function.assumable_by) == 0
    ])
    error_message = "No other function's role may be assumed: most of them reach Claims."
  }
}

run "the_judge_reads_and_writes_eval_runs_and_calls_one_model" {
  command = plan

  assert {
    condition = { for s in data.aws_iam_policy_document.evaluation.statement : s.sid => { actions = s.actions, resources = s.resources } } == {
      KeepEvalRuns = {
        actions   = toset(["s3:AbortMultipartUpload", "s3:GetObject", "s3:PutObject"])
        resources = toset(["arn:aws:s3:::agent/test-runs/*"])
      }
      FindEvalRuns = {
        actions   = toset(["s3:GetBucketLocation", "s3:ListBucket", "s3:ListBucketMultipartUploads"])
        resources = toset(["arn:aws:s3:::agent"])
      }
      CallJudge = {
        actions   = toset(["bedrock:InvokeModel"])
        resources = toset(["arn:aws:bedrock:us-east-1::foundation-model/amazon.nova-pro-v1:0"])
      }
    }
    error_message = "Whoever starts a job works with this role, so it may touch Eval Runs only."
  }

  # Without both, a job of another account could use the role.
  assert {
    condition = { for c in one(data.aws_iam_policy_document.evaluation_assume.statement).condition : c.variable => c.values } == {
      "aws:SourceAccount" = tolist(["123456789012"])
      "aws:SourceArn"     = tolist(["arn:aws:bedrock:us-east-1:123456789012:evaluation-job/*"])
    }
    error_message = "Only this account's evaluation jobs may use the role."
  }

  # Bootstrap lets the test role pass this name.
  assert {
    condition     = aws_iam_role.evaluation.name == "aip-c01-capstone-dev-claims-handling-evaluation" && aws_iam_role.evaluation.tags == null
    error_message = "The role must have the name the test role may pass, and no tags of its own."
  }
}

run "the_evals_find_everything_in_one_parameter" {
  command = plan

  assert {
    condition     = aws_ssm_parameter.policy_search_evals.name == "/aip-c01-capstone/dev/claims-handling/policy-search-evals"
    error_message = "The evals read this name (evals.policy_search.deployed)."
  }

  assert {
    condition = (
      toset(keys(jsondecode(aws_ssm_parameter.policy_search_evals.insecure_value))) == toset(["search_role_arn", "search_environment", "judge_role_arn", "bucket"])
      && jsonencode(jsondecode(aws_ssm_parameter.policy_search_evals.insecure_value).search_environment) == jsonencode(local.policy_index_environment)
      && jsondecode(aws_ssm_parameter.policy_search_evals.insecure_value).bucket == "aip-c01-capstone-dev-claims-handling-agent-123456789012"
    )
    error_message = "The branch's search must run with the settings the deployed one has."
  }
}

run "eval_runs_dont_pile_up" {
  command = plan

  assert {
    condition     = [for r in aws_s3_bucket_lifecycle_configuration.agent.rule : one(r.expiration).days if one(r.filter).prefix == "test-runs/"] == [30]
    error_message = "What a run leaves in the bucket must go after 30 days."
  }
}
