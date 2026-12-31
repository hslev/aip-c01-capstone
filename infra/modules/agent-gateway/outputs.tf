output "gateway_arn" {
  description = "ARN of the Gateway, for its callers' bedrock-agentcore:InvokeGateway."
  value       = aws_bedrockagentcore_gateway.this.gateway_arn
}

output "gateway_url" {
  description = "Address that MCP requests are posted to."
  value       = aws_bedrockagentcore_gateway.this.gateway_url
}

output "gateway_name" {
  description = "Name of the Gateway; its id adds ten characters."
  value       = aws_bedrockagentcore_gateway.this.name
}

output "policy_engine_name" {
  description = "Name of the policy engine; its id adds ten characters."
  value       = aws_bedrockagentcore_policy_engine.this.name
}

output "role_name" {
  description = "Name of the Gateway's own role."
  value       = aws_iam_role.this.name
}

output "tool_names" {
  description = "What callers have to call each tool."
  value       = local.actions
}

output "permits" {
  description = "Every Cedar policy, by name; whatever they don't permit is denied."
  value       = { for name, policy in aws_bedrockagentcore_policy.this : name => one(one(policy.definition).cedar).statement }
}
