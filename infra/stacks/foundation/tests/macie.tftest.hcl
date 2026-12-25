# Offline: Macie, which every stack's buckets come under (#120), planned against a
# mocked AWS provider. A mock can't drift, so no test here shows that an apply leaves a
# paused Macie paused; bootstrap's tests hold that CI has no right to turn it back on.

mock_provider "aws" {
  mock_resource "aws_cognito_user_pool" {
    defaults = { id = "us-east-1_mockpool" }
  }
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{}" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/mock" }
  }
}

# Inputs: tests/terraform.tfvars (shared by every test file).

run "macie_is_on" {
  command = plan

  assert {
    condition     = aws_macie2_account.this.status == "ENABLED"
    error_message = "Without Macie nothing checks the redacted copies in the intake bucket."
  }
}
