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

# The settlement agent's tools and its role (#176): one tool, and a role that reaches
# nothing but the Gateway. Expected values come from the ticket and spec #169.

run "cedar_lets_the_agent_search_the_policy_and_nothing_else" {
  command = plan

  assert {
    condition = module.agent_gateway.permits == {
      agent_search_policy = trimspace(<<-CEDAR
        permit(
          principal == AgentCore::IamEntity::"arn:aws:sts::123456789012:assumed-role/aip-c01-capstone-dev-claims-handling-agent",
          action == AgentCore::Action::"search-policy___search_policy",
          resource == AgentCore::Gateway::"arn:aws:bedrock-agentcore:us-east-1:123456789012:gateway/mock-a1b2c3d4e5"
        );
      CEDAR
      )
    }
    error_message = "What isn't permitted is denied, so this must be the only policy."
  }
}

run "the_agent_reaches_the_gateway_and_nothing_else" {
  command = plan

  # So no database, no Claim, no secret, no AppConfig and no Prompt Management.
  assert {
    condition = { for s in data.aws_iam_policy_document.agent.statement : one(s.actions) => one(s.resources) } == {
      "bedrock-agentcore:InvokeGateway" = "arn:aws:bedrock-agentcore:us-east-1:123456789012:gateway/mock-a1b2c3d4e5"
    }
    error_message = "The agent's one right is to call its own Gateway."
  }

  # Its rights can come from nowhere else.
  assert {
    condition = (
      length(regexall("role\\s+= aws_iam_role\\.agent\\.", join("", [for name in fileset(".", "*.tf") : file(name)]))) == 1
      && aws_iam_role_policy.agent.role == "aip-c01-capstone-dev-claims-handling-agent"
    )
    error_message = "The agent's role must have one policy."
  }
}

run "only_evals_and_agentcore_become_the_agent" {
  command = plan

  assert {
    condition = { for s in data.aws_iam_policy_document.agent_assume.statement : s.sid => {
      effect     = s.effect
      actions    = s.actions
      principals = { for p in s.principals : p.type => p.identifiers }
      conditions = { for c in s.condition : "${c.test} ${c.variable}" => toset(c.values) }
      } } == {
      AgentCore = {
        effect     = "Allow"
        actions    = toset(["sts:AssumeRole"])
        principals = { Service = toset(["bedrock-agentcore.amazonaws.com"]) }
        conditions = {
          "StringEquals aws:SourceAccount" = toset(["123456789012"])
          "ArnLike aws:SourceArn"          = toset(["arn:aws:bedrock-agentcore:us-east-1:123456789012:runtime/*"])
        }
      }
      Evals = {
        effect     = "Allow"
        actions    = toset(["sts:AssumeRole"])
        principals = { AWS = toset(["arn:aws:iam::123456789012:root"]) }
        conditions = {
          "ArnLike aws:PrincipalArn" = toset([
            "arn:aws:iam::123456789012:role/aip-c01-capstone-dev-ci-test-runner",
            "arn:aws:iam::123456789012:role/aws-reserved/sso.amazonaws.com/*AWSReservedSSO_AdministratorAccess_*",
          ])
        }
      }
    }
    error_message = "From outside, only the CI test role and the SSO admin role may assume the agent's role."
  }
}

run "the_search_tool_is_the_search_lambda" {
  command = plan

  assert {
    condition     = module.agent_gateway.tool_names == { search_policy = "search-policy___search_policy" }
    error_message = "This is the only tool so far."
  }

  # The model learns the topics from the tool's description: AgentCore's schemas know no
  # enums. A topic that searches leave out would always find nothing.
  assert {
    condition = toset(local.policy_topics) == setsubtract(
      toset(flatten(regexall("= \"([a-z_]+)\"\n", split("def searchable", file("../../../backend/claims-handling/core/src/claims_handling/domain/policy_passage.py"))[0]))),
      toset(["other_coverages", "general_terms"]),
    )
    error_message = "The tool must offer every topic that a search can find."
  }

  assert {
    condition     = strcontains(file("../../../backend/claims-handling/core/src/claims_handling/adapters/agent_gateway.py"), "\"${module.agent_gateway.tool_names["search_policy"]}\"")
    error_message = "The code must call the tool by the name that the Gateway gives it."
  }
}

run "the_gateways_address_is_published" {
  command = plan

  assert {
    condition = (
      aws_ssm_parameter.agent_gateway_url.name == "/aip-c01-capstone/dev/claims-handling/agent-gateway-url"
      && aws_ssm_parameter.agent_gateway_url.insecure_value == "https://mock-a1b2c3d4e5.gateway.bedrock-agentcore.us-east-1.amazonaws.com/mcp"
    )
    error_message = "Evals find the Gateway by this name."
  }
}

# cost-guard finds the roles it stops by this tag. A mocked provider fills in no default
# tags, so this reads the provider's block, and that no role replaces what it sets.
run "every_new_role_has_the_project_tag" {
  command = plan

  assert {
    condition     = can(regex("default_tags \\{\\s+tags = \\{\\s+Project\\s+= var\\.project\\s", file("providers.tf"))) && var.project == "aip-c01-capstone"
    error_message = "The provider must give every resource the Project tag."
  }

  assert {
    condition     = aws_iam_role.agent.tags == null && !can(regex("\\stags\\s+=", file("../../modules/agent-gateway/main.tf")))
    error_message = "A role's own tags could replace the Project tag."
  }
}
