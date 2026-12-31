locals {
  # The id is the name and ten more characters, made after the role.
  gateway_arn_pattern = "arn:aws:bedrock-agentcore:${var.region}:${var.aws_account_id}:gateway/${var.name}-*"

  # A target's name takes no underscore, and what callers and policies see is
  # <target>___<tool>. One target for each tool, as each has its own function.
  targets = { for tool in keys(var.tools) : tool => replace(tool, "_", "-") }
  actions = { for tool, target in local.targets : tool => "${target}___${tool}" }

  permits = merge([
    for key, caller in var.callers : {
      for tool in caller.tools : "${key}_${tool}" => { role_name = caller.role_name, action = local.actions[tool] }
    }
  ]...)
}

data "aws_iam_policy_document" "assume" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["bedrock-agentcore.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [var.aws_account_id]
    }
    condition {
      test     = "ArnLike"
      variable = "aws:SourceArn"
      values   = [local.gateway_arn_pattern]
    }
  }
}

resource "aws_iam_role" "this" {
  name               = "${var.name}-gateway"
  description        = "What the ${var.name} Gateway may use: its tools' functions and its policy engine"
  assume_role_policy = data.aws_iam_policy_document.assume.json
}

data "aws_iam_policy_document" "gateway" {
  statement {
    sid       = "CallTools"
    effect    = "Allow"
    actions   = ["lambda:InvokeFunction"]
    resources = [for tool in values(var.tools) : tool.function_arn]
  }

  statement {
    sid       = "ReadPolicyEngine"
    effect    = "Allow"
    actions   = ["bedrock-agentcore:GetPolicyEngine"]
    resources = [aws_bedrockagentcore_policy_engine.this.policy_engine_arn]
  }

  # AWS checks both resources for each action.
  statement {
    sid    = "AskPolicyEngine"
    effect = "Allow"
    actions = [
      "bedrock-agentcore:AuthorizeAction",
      "bedrock-agentcore:PartiallyAuthorizeActions",
    ]
    resources = [aws_bedrockagentcore_policy_engine.this.policy_engine_arn, local.gateway_arn_pattern]
  }
}

resource "aws_iam_role_policy" "gateway" {
  name   = "gateway"
  role   = aws_iam_role.this.name
  policy = data.aws_iam_policy_document.gateway.json
}

resource "aws_bedrockagentcore_policy_engine" "this" {
  # No hyphens in this name.
  name        = replace(var.name, "-", "_")
  description = "Who may call which tool of the ${var.name} Gateway"
}

resource "aws_bedrockagentcore_gateway" "this" {
  name            = var.name
  description     = "Tools of ${var.name}"
  role_arn        = aws_iam_role.this.arn
  protocol_type   = "MCP"
  authorizer_type = "AWS_IAM"
  # No exception_level: DEBUG would pass a function's own error on to the caller.

  protocol_configuration {
    mcp {
      supported_versions = ["2025-11-25"]
    }
  }

  # An engine with no policies denies everything.
  policy_engine_configuration {
    arn  = aws_bedrockagentcore_policy_engine.this.policy_engine_arn
    mode = "ENFORCE"
  }

  # AWS tries the role's rights when it attaches the engine.
  depends_on = [aws_iam_role_policy.gateway]
}

resource "aws_bedrockagentcore_gateway_target" "this" {
  for_each = var.tools

  name               = local.targets[each.key]
  description        = "The function behind ${each.key}"
  gateway_identifier = aws_bedrockagentcore_gateway.this.gateway_id

  credential_provider_configuration {
    gateway_iam_role {}
  }

  target_configuration {
    mcp {
      lambda {
        lambda_arn = each.value.function_arn

        tool_schema {
          inline_payload {
            name        = each.key
            description = each.value.description

            input_schema {
              type = "object"

              dynamic "property" {
                for_each = each.value.input

                content {
                  name        = property.key
                  type        = property.value.type
                  description = property.value.description
                  required    = property.value.required
                }
              }
            }
          }
        }
      }
    }
  }
}

# Cedar denies what nothing permits, so these are the whole of the access. AWS writes an
# assumed role without its session's name, so one text fits every session.
resource "aws_bedrockagentcore_policy" "this" {
  for_each = local.permits

  name             = each.key
  description      = "${each.value.role_name} may call ${each.value.action}"
  policy_engine_id = aws_bedrockagentcore_policy_engine.this.policy_engine_id
  validation_mode  = "FAIL_ON_ANY_FINDINGS"

  definition {
    cedar {
      statement = trimspace(<<-CEDAR
        permit(
          principal == AgentCore::IamEntity::"arn:aws:sts::${var.aws_account_id}:assumed-role/${each.value.role_name}",
          action == AgentCore::Action::"${each.value.action}",
          resource == AgentCore::Gateway::"${aws_bedrockagentcore_gateway.this.gateway_arn}"
        );
      CEDAR
      )
    }
  }

  # AWS checks the action against the Gateway's tools.
  depends_on = [aws_bedrockagentcore_gateway_target.this]
}
