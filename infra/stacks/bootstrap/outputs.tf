output "state_bucket_name" {
  description = "Bucket every stack's backend block points at."
  value       = aws_s3_bucket.state.bucket
}

output "state_kms_key_arn" {
  description = "KMS key that encrypts state; the plan and apply roles use it."
  value       = aws_kms_key.state.arn
}

output "ci_role_arns" {
  description = "GitHub Actions OIDC roles by job kind (plan, apply, test_runner); set as the workflows' role-to-assume."
  value       = { for k, role in aws_iam_role.ci : k => role.arn }
}

output "github_oidc_provider_arn" {
  description = "IAM OIDC provider for token.actions.githubusercontent.com."
  value       = aws_iam_openid_connect_provider.github.arn
}
