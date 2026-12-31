# Offline: the agent-gateway concept, planned against a mocked AWS provider.
# Expected values come from #176 and AWS's own text of a Cedar policy (AgentCore devguide,
# "Principal-scoped policies" and "Policy scope").

mock_provider "aws" {
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{}" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/example-dev-agent-gateway" }
  }
  mock_resource "aws_bedrockagentcore_policy_engine" {
    defaults = {
      policy_engine_arn = "arn:aws:bedrock-agentcore:us-east-1:123456789012:policy-engine/example_dev_agent-a1b2c3d4e5"
      policy_engine_id  = "example_dev_agent-a1b2c3d4e5"
    }
  }
  mock_resource "aws_bedrockagentcore_gateway" {
    defaults = {
      gateway_arn = "arn:aws:bedrock-agentcore:us-east-1:123456789012:gateway/example-dev-agent-f6g7h8i9j0"
      gateway_id  = "example-dev-agent-f6g7h8i9j0"
      gateway_url = "https://example-dev-agent-f6g7h8i9j0.gateway.bedrock-agentcore.us-east-1.amazonaws.com/mcp"
    }
  }
}

variables {
  name           = "example-dev-agent"
  aws_account_id = "123456789012"
  region         = "us-east-1"
  tools = {
    find_book = {
      description  = "Finds a book."
      function_arn = "arn:aws:lambda:us-east-1:123456789012:function:find-book"
      input = {
        title = { description = "Its title." }
        shelf = { description = "Where to look.", required = false }
      }
    }
    burn_book = {
      description  = "Burns a book."
      function_arn = "arn:aws:lambda:us-east-1:123456789012:function:burn-book"
      input        = { title = { description = "Its title." } }
    }
  }
  callers = {
    reader = { role_name = "example-dev-reader", tools = ["find_book"] }
  }
}

run "only_what_is_allowed_by_name_is_permitted" {
  command = plan

  # Cedar denies what no policy permits, so this one statement is the whole of the
  # access: burn_book is a tool that nobody was given.
  assert {
    condition = { for name, policy in aws_bedrockagentcore_policy.this : name => one(one(policy.definition).cedar).statement } == {
      reader_find_book = trimspace(<<-CEDAR
        permit(
          principal == AgentCore::IamEntity::"arn:aws:sts::123456789012:assumed-role/example-dev-reader",
          action == AgentCore::Action::"find-book___find_book",
          resource == AgentCore::Gateway::"arn:aws:bedrock-agentcore:us-east-1:123456789012:gateway/example-dev-agent-f6g7h8i9j0"
        );
      CEDAR
      )
    }
    error_message = "One permit for each tool that a role was given, and none for the rest."
  }

  # LOG_ONLY would let every call through.
  assert {
    condition = (
      one(aws_bedrockagentcore_gateway.this.policy_engine_configuration).mode == "ENFORCE"
      && one(aws_bedrockagentcore_gateway.this.policy_engine_configuration).arn == aws_bedrockagentcore_policy_engine.this.policy_engine_arn
    )
    error_message = "The Gateway must enforce the policies."
  }

  assert {
    condition     = alltrue([for policy in aws_bedrockagentcore_policy.this : policy.validation_mode == "FAIL_ON_ANY_FINDINGS"])
    error_message = "A policy that permits everything, or nothing, must fail the apply."
  }
}

run "without_callers_nothing_is_permitted" {
  command = plan

  variables {
    callers = {}
  }

  assert {
    condition     = length(aws_bedrockagentcore_policy.this) == 0 && one(aws_bedrockagentcore_gateway.this.policy_engine_configuration).mode == "ENFORCE"
    error_message = "The default must be that everyone is denied."
  }
}

run "a_caller_can_be_given_only_a_tool_that_exists" {
  command = plan

  variables {
    callers = { reader = { role_name = "example-dev-reader", tools = ["fnd_book"] } }
  }

  expect_failures = [var.callers]
}

run "callers_prove_who_they_are_with_iam" {
  command = plan

  assert {
    condition     = aws_bedrockagentcore_gateway.this.authorizer_type == "AWS_IAM"
    error_message = "Cedar's principal must be the role that signed the call."
  }

  # DEBUG would answer with a function's own error message.
  assert {
    condition     = aws_bedrockagentcore_gateway.this.exception_level == null
    error_message = "The Gateway must not pass on the details of an error."
  }
}

run "each_tool_is_a_lambda_that_the_gateways_role_calls" {
  command = plan

  assert {
    condition = { for name, target in aws_bedrockagentcore_gateway_target.this : name => {
      target   = target.name
      function = one(one(one(target.target_configuration).mcp).lambda).lambda_arn
      required = { for p in one(one(one(one(one(one(target.target_configuration).mcp).lambda).tool_schema).inline_payload).input_schema).property : p.name => p.required }
      } } == {
      find_book = { target = "find-book", function = "arn:aws:lambda:us-east-1:123456789012:function:find-book", required = { title = true, shelf = false } }
      burn_book = { target = "burn-book", function = "arn:aws:lambda:us-east-1:123456789012:function:burn-book", required = { title = true } }
    }
    error_message = "Each tool must reach its own function, with the input it was described with."
  }

  assert {
    condition     = alltrue([for target in aws_bedrockagentcore_gateway_target.this : length(one(target.credential_provider_configuration).gateway_iam_role) == 1])
    error_message = "The Gateway must call a function with its own role."
  }

  assert {
    condition = { for s in data.aws_iam_policy_document.gateway.statement : s.sid => { actions = s.actions, resources = s.resources } } == {
      CallTools = {
        actions = toset(["lambda:InvokeFunction"])
        resources = toset([
          "arn:aws:lambda:us-east-1:123456789012:function:burn-book",
          "arn:aws:lambda:us-east-1:123456789012:function:find-book",
        ])
      }
      ReadPolicyEngine = {
        actions   = toset(["bedrock-agentcore:GetPolicyEngine"])
        resources = toset(["arn:aws:bedrock-agentcore:us-east-1:123456789012:policy-engine/example_dev_agent-a1b2c3d4e5"])
      }
      AskPolicyEngine = {
        actions = toset(["bedrock-agentcore:AuthorizeAction", "bedrock-agentcore:PartiallyAuthorizeActions"])
        resources = toset([
          "arn:aws:bedrock-agentcore:us-east-1:123456789012:gateway/example-dev-agent-*",
          "arn:aws:bedrock-agentcore:us-east-1:123456789012:policy-engine/example_dev_agent-a1b2c3d4e5",
        ])
      }
    }
    error_message = "The Gateway's role may call these functions and ask this policy engine."
  }

  # Without both, a Gateway of another account could use the role.
  assert {
    condition = { for c in one(data.aws_iam_policy_document.assume.statement).condition : c.variable => c.values } == {
      "aws:SourceAccount" = tolist(["123456789012"])
      "aws:SourceArn"     = tolist(["arn:aws:bedrock-agentcore:us-east-1:123456789012:gateway/example-dev-agent-*"])
    }
    error_message = "Only this Gateway may use the role."
  }
}
