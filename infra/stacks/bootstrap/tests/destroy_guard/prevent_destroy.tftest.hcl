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
}

variables {
  environment             = "dev"
  aws_account_id          = "123456789012"
  region                  = "us-east-1"
  sso_permission_set_name = "AdministratorAccess"
}

run "apply_then_cleanup_must_be_refused" {
  command = apply
}
