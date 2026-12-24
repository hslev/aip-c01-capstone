# insecure_value: these are identifiers, not secrets. `value` is always marked
# sensitive, which would hide every resource that uses one from the plan.

output "user_pool_id" {
  description = "Cognito user pool that holds staff users."
  value       = data.aws_ssm_parameter.contract["user-pool-id"].insecure_value
}

output "web_client_id" {
  description = "App client of the web app (managed login, code flow)."
  value       = data.aws_ssm_parameter.contract["web-client-id"].insecure_value
}

output "machine_client_id" {
  description = "App client of evals and `cloud` tests (admin password flow only)."
  value       = data.aws_ssm_parameter.contract["machine-client-id"].insecure_value
}

output "auth_domain" {
  description = "Host of Cognito managed login, without a scheme."
  value       = data.aws_ssm_parameter.contract["auth-domain"].insecure_value
}

output "issuer" {
  description = "Issuer (`iss`) of the pool's tokens."
  value       = data.aws_ssm_parameter.contract["issuer"].insecure_value
}

output "ops_alarm_topic_arn" {
  description = "Topic a stack's alarms notify; it emails the operator."
  value       = data.aws_ssm_parameter.contract["ops-alarm-topic-arn"].insecure_value
}
