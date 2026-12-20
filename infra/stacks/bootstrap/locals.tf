locals {
  # Every resource this project creates is named <project>-<env>-...
  name_prefix       = "${var.project}-${var.environment}"
  state_bucket_name = "${local.name_prefix}-tfstate-${var.aws_account_id}"
}
