output "planted_missing" {
  description = "Points at a resource that was never declared."
  value       = aws_s3_bucket.planted_does_not_exist.id
}
