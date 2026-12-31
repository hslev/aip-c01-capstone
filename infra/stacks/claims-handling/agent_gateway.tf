# The settlement agent's tools (#176). Being in `tools` opens nothing: a tool is closed to
# the agent until `callers` names it.

locals {
  # What a search can find; the other two topics are left out of every search. A test
  # compares this with the code.
  policy_topics = [
    "building_coverage",
    "contents_coverage",
    "deductibles",
    "definitions",
    "exclusions",
    "loss_settlement",
    "not_insured",
  ]
}

module "agent_gateway" {
  source = "../../modules/agent-gateway"

  name           = "${local.name_prefix}-agent"
  aws_account_id = var.aws_account_id
  region         = var.region

  tools = {
    search_policy = {
      description  = "Searches the flood insurance policy by meaning and by words. Returns at most five passages, best first, each with the ids of the clauses it holds. No passages means that nothing matched: try other words."
      function_arn = module.search_policy.function_arn
      input = {
        question = { description = "What to look for, in at most 1,000 characters." }
        topic = {
          description = "Narrows the search to one topic: ${join(", ", local.policy_topics)}. Leave it out to search them all."
          required    = false
        }
      }
    }
  }

  callers = {
    agent = { role_name = aws_iam_role.agent.name, tools = ["search_policy"] }
  }
}

# For the evals and cloud tests, which read it by name. No stack does, so it isn't in the
# contract module.
resource "aws_ssm_parameter" "agent_gateway_url" {
  name = "/${var.project}/${var.environment}/claims-handling/agent-gateway-url"
  type = "String"
  # insecure_value: not a secret, so plans show it.
  insecure_value = module.agent_gateway.gateway_url
}
