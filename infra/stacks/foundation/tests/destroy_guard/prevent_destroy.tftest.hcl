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
  # The provider validates the pool id's shape on the resources that use it.
  mock_resource "aws_cognito_user_pool" {
    defaults = { id = "us-east-1_mockpool" }
  }
}

# Inputs: tests/terraform.tfvars (shared by every test file).

run "apply_then_cleanup_must_be_refused" {
  command = apply
}
