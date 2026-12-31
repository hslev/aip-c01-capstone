# The settlement agent's role. It reaches its own Gateway and nothing else: no Claim, no
# database, no secret (ADR 0004 of this context). The agent itself comes with #177.

data "aws_iam_policy_document" "agent_assume" {
  statement {
    sid     = "AgentCore"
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
    # The Runtime's id is made after the role.
    condition {
      test     = "ArnLike"
      variable = "aws:SourceArn"
      values   = ["arn:aws:bedrock-agentcore:${var.region}:${var.aws_account_id}:runtime/*"]
    }
  }

  # Evals and cloud tests work as the agent: from CI, and from the owner's laptop. The
  # account as principal lets nobody in by itself; the condition names the two roles.
  statement {
    sid     = "Evals"
    effect  = "Allow"
    actions = ["sts:AssumeRole"]

    principals {
      type        = "AWS"
      identifiers = ["arn:aws:iam::${var.aws_account_id}:root"]
    }
    condition {
      test     = "ArnLike"
      variable = "aws:PrincipalArn"
      values   = local.eval_role_arns
    }
  }
}

resource "aws_iam_role" "agent" {
  name               = "${local.name_prefix}-agent"
  description        = "What the settlement agent may use: its Gateway"
  assume_role_policy = data.aws_iam_policy_document.agent_assume.json
}

data "aws_iam_policy_document" "agent" {
  statement {
    sid       = "CallGateway"
    effect    = "Allow"
    actions   = ["bedrock-agentcore:InvokeGateway"]
    resources = [module.agent_gateway.gateway_arn]
  }
}

resource "aws_iam_role_policy" "agent" {
  name   = "agent"
  role   = aws_iam_role.agent.name
  policy = data.aws_iam_policy_document.agent.json
}
