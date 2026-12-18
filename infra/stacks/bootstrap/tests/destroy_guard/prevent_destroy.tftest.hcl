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
  # Attributes the provider validates as ARNs need ARN-shaped mock values.
  mock_resource "aws_sns_topic" {
    defaults = { arn = "arn:aws:sns:us-east-1:123456789012:mock" }
  }
  mock_resource "aws_ce_anomaly_monitor" {
    defaults = { arn = "arn:aws:ce::123456789012:anomalymonitor/mock" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/mock" }
  }
  mock_resource "aws_lambda_function" {
    defaults = { arn = "arn:aws:lambda:us-east-1:123456789012:function:mock" }
  }
}

variables {
  environment             = "dev"
  aws_account_id          = "123456789012"
  region                  = "us-east-1"
  sso_permission_set_name = "AdministratorAccess"
  budget_alert_email      = "owner@example.com"
  # Stand-in for the built zip: the provider is mocked, only its hash is read.
  cost_guard_zip = "tests/fixtures/cost-guard.zip"
}

run "apply_then_cleanup_must_be_refused" {
  command = apply
}
