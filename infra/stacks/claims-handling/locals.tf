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

  # The only outside callers that may take over a role evals run under: CI's test role, and
  # the owner's SSO role. No such role may reach a Claim.
  eval_role_arns = [
    "arn:aws:iam::${var.aws_account_id}:role/${var.project}-${var.environment}-ci-test-runner",
    # A home region outside us-east-1 adds a path segment, and AWS a random suffix.
    "arn:aws:iam::${var.aws_account_id}:role/aws-reserved/sso.amazonaws.com/*AWSReservedSSO_${var.sso_permission_set_name}_*",
  ]

  # What every function that uses the database is told about it.
  database_environment = {
    CLAIMS_HANDLING_DATABASE_CLUSTER_ARN = aws_rds_cluster.claims.arn
    CLAIMS_HANDLING_DATABASE_SECRET_ARN  = one(aws_rds_cluster.claims.master_user_secret).secret_arn
    CLAIMS_HANDLING_DATABASE_NAME        = aws_rds_cluster.claims.database_name
  }
}
