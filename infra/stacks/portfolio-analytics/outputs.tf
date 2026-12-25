output "lake_bucket_name" {
  description = "Bucket with the raw snapshots (raw/) and the Iceberg tables' files (iceberg/)."
  value       = aws_s3_bucket.lake.bucket
}

output "athena_workgroup_name" {
  description = "Workgroup every query over the Portfolio runs in."
  value       = aws_athena_workgroup.portfolio.name
}

output "glue_database_names" {
  description = "Databases by role: raw (source files) and portfolio (tables to query)."
  value = {
    raw       = aws_glue_catalog_database.portfolio_raw.name
    portfolio = aws_glue_catalog_database.portfolio.name
  }
}
