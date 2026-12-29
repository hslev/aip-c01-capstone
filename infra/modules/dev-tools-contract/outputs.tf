# insecure_value: both are public. `value` is always marked sensitive, which would
# hide the CloudFront origin from the plan.

output "api_domain" {
  description = "Host of the dev tools' API, without a scheme."
  value       = data.aws_ssm_parameter.contract["api-domain"].insecure_value
}

output "api_stage" {
  description = "The API's stage: the first segment of every path, `/<stage>/persona-token`."
  value       = data.aws_ssm_parameter.contract["api-stage"].insecure_value
}
