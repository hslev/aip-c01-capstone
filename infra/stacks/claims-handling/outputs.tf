# For `mise run //infra:macie:configure` and `//infra:macie:verify-redacted`.

output "intake_bucket_name" {
  description = "The one bucket Macie reads."
  value       = aws_s3_bucket.intake.bucket
}

output "policy_number_identifier_id" {
  description = "Macie's id for our policy-number format."
  value       = aws_macie2_custom_data_identifier.policy_number.id
}
