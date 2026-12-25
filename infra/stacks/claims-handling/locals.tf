locals {
  # Every resource this project creates is named <project>-<env>-...
  name_prefix = "${var.project}-${var.environment}-claims-handling"

  # What the intake bucket holds, by the start of the key. The code has the same list
  # (IntakePrefix in claims_handling.domain), and a test compares the two.
  intake_prefixes = {
    uploads    = "claims/"
    extraction = "extraction/"
    redacted   = "redacted/"
  }
  intake_objects = { for kind, prefix in local.intake_prefixes : kind => "${aws_s3_bucket.intake.arn}/${prefix}*" }

  # The metrics' `service`, as in each package's telemetry.py.
  api_service      = "claims-handling-api"
  live_service     = "claims-handling-live"
  pipeline_service = "claims-handling-pipeline"

  # What every function that uses the database is told about it.
  database_environment = {
    CLAIMS_HANDLING_DATABASE_CLUSTER_ARN = aws_rds_cluster.claims.arn
    CLAIMS_HANDLING_DATABASE_SECRET_ARN  = one(aws_rds_cluster.claims.master_user_secret).secret_arn
    CLAIMS_HANDLING_DATABASE_NAME        = aws_rds_cluster.claims.database_name
  }
}
