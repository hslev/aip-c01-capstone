output "state_bucket_name" {
  description = "Bucket every stack's backend block points at."
  value       = aws_s3_bucket.state.bucket
}

output "state_kms_key_arn" {
  description = "KMS key that encrypts state; CI roles need kms:Decrypt/Encrypt on it."
  value       = aws_kms_key.state.arn
}
