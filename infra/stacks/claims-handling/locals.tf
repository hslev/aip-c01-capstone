locals {
  # Every resource this project creates is named <project>-<env>-...
  name_prefix = "${var.project}-${var.environment}-claims-handling"

  # What every function that uses the database is told about it.
  database_environment = {
    CLAIMS_HANDLING_DATABASE_CLUSTER_ARN = aws_rds_cluster.claims.arn
    CLAIMS_HANDLING_DATABASE_SECRET_ARN  = one(aws_rds_cluster.claims.master_user_secret).secret_arn
    CLAIMS_HANDLING_DATABASE_NAME        = aws_rds_cluster.claims.database_name
  }
}
