# Destroy guard: applies the stack against a mocked provider so that tofu
# test's cleanup has to destroy it. Resources with prevent_destroy make that
# cleanup fail, which is the point: this file is EXPECTED TO FAIL.
#
# Run it only through infra/scripts/assert-prevent-destroy.sh, which asserts
# that the failure names every resource listed in that script's arguments.
# It lives outside tests/ so a plain `tofu test` skips it.

mock_provider "aws" {
  # The mocked policy JSON must parse, or the apply fails before cleanup.
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{}" }
  }
  mock_data "aws_bedrock_foundation_model_agreement_offers" {
    defaults = { offers = [{ offer_id = "offer-mock", offer_token = "mock", term_details = [] }] }
  }
  # Attributes the provider validates as ARNs need ARN-shaped mock values.
  mock_resource "aws_sns_topic" {
    defaults = { arn = "arn:aws:sns:us-east-1:123456789012:mock" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/mock" }
  }
  mock_resource "aws_iam_policy" {
    defaults = { arn = "arn:aws:iam::123456789012:policy/mock" }
  }
  mock_resource "aws_lambda_function" {
    defaults = { arn = "arn:aws:lambda:us-east-1:123456789012:function:mock" }
  }
}

# Inputs: tests/terraform.tfvars (shared by every test file).

run "apply_then_cleanup_must_be_refused" {
  command = apply
}
