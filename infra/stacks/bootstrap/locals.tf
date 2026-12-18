locals {
  state_bucket_name = "${var.project}-${var.environment}-tfstate-${var.aws_account_id}"
}
