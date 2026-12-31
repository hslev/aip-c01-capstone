# The stack's tofu tests can read a module only through its outputs, so the
# function's checked attributes are outputs too.

output "function_name" {
  description = "Lambda function name."
  value       = aws_lambda_function.this.function_name
}

output "function_arn" {
  description = "Lambda function ARN (unqualified)."
  value       = aws_lambda_function.this.arn
}

output "role_name" {
  description = "Execution role name."
  value       = aws_iam_role.this.name
}

output "role_arn" {
  description = "Execution role ARN."
  value       = aws_iam_role.this.arn
}

output "handler" {
  description = "Handler the function runs."
  value       = aws_lambda_function.this.handler
}

output "runtime" {
  description = "Lambda runtime."
  value       = aws_lambda_function.this.runtime
}

output "architectures" {
  description = "Instruction set architectures."
  value       = aws_lambda_function.this.architectures
}

output "source_code_hash" {
  description = "Hash of the deployed zip."
  value       = aws_lambda_function.this.source_code_hash
}

output "environment_variables" {
  description = "Environment the function runs with."
  value       = one(aws_lambda_function.this.environment).variables
}

output "layers" {
  description = "Layers the function runs with: the OpenTelemetry layer, or none."
  value       = aws_lambda_function.this.layers
}

output "tracing_mode" {
  description = "X-Ray mode: Active when traced."
  value       = one(aws_lambda_function.this.tracing_config).mode
}

output "assumable_by" {
  description = "Who else may assume the function's role; empty for nearly every function."
  value       = var.assumable_by
}
