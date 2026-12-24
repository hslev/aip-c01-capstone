output "site_url" {
  description = "The deployed site. Goes into the foundation stack's web_origins (envs/<env>.tfvars) after the first apply."
  value       = local.site_url
}

output "site_bucket_name" {
  description = "Bucket `//infra:web:publish` uploads the build to."
  value       = aws_s3_bucket.site.bucket
}

output "distribution_id" {
  description = "Distribution `//infra:web:publish` invalidates."
  value       = aws_cloudfront_distribution.site.id
}
