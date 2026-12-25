locals {
  # Every resource this project creates is named <project>-<env>-...
  name_prefix = "${var.project}-${var.environment}"

  # The admin CLI finds the lake bucket, the workgroup and the databases by these
  # names (backend/portfolio-analytics/admin, settings.py and compose.py).
  bucket_names = {
    lake           = "${local.name_prefix}-portfolio-lake-${var.aws_account_id}"
    athena_results = "${local.name_prefix}-portfolio-athena-${var.aws_account_id}"
  }
}
