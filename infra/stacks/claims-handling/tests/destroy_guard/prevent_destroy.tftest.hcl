# Destroy guard: EXPECTED TO FAIL in its cleanup, which prevent_destroy refuses.
# Run it only through infra/scripts/assert-prevent-destroy.sh, which asserts that
# the failure names every resource in must_survive.txt.

mock_provider "aws" {
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{}" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/mock" }
  }
  mock_resource "aws_rds_cluster" {
    defaults = {
      arn                = "arn:aws:rds:us-east-1:123456789012:cluster:mock"
      master_user_secret = [{ secret_arn = "arn:aws:secretsmanager:us-east-1:123456789012:secret:mock", kms_key_id = "mock", secret_status = "active" }]
    }
  }
}

# Inputs: tests/terraform.tfvars (shared by every test file).

run "apply_then_cleanup_must_be_refused" {
  command = apply
}
