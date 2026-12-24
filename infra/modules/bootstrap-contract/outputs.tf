# insecure_value: an ARN is no secret. `value` is always marked sensitive, which
# would hide every resource that uses it from the plan.

output "ops_alarm_topic_arn" {
  description = "Topic that emails the operator. Never the budget-alarm topic, which fires the kill switch."
  value       = data.aws_ssm_parameter.contract["ops-alarm-topic-arn"].insecure_value
}
