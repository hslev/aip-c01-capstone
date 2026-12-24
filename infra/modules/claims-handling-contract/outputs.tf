# insecure_value: all are public. `value` is always marked sensitive, which would
# hide the CloudFront origin from the plan.

output "api_domain" {
  description = "Host of the Claims Handling API, without a scheme."
  value       = data.aws_ssm_parameter.contract["api-domain"].insecure_value
}

output "api_stage" {
  description = "The API's stage: the first segment of every path, `/<stage>/claims`."
  value       = data.aws_ssm_parameter.contract["api-stage"].insecure_value
}

output "upload_origin" {
  description = "Origin the browser uploads documents to, for the page's connect-src."
  value       = data.aws_ssm_parameter.contract["upload-origin"].insecure_value
}
