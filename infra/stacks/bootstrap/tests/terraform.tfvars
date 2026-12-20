# Shared inputs for every tofu test of this stack: tofu test loads this file
# for tests/*.tftest.hcl, and the prevent_destroy guard passes it to
# tests/destroy_guard/ with -var-file. Fakes only: the providers are mocked.
environment             = "dev"
aws_account_id          = "123456789012"
region                  = "us-east-1"
sso_permission_set_name = "AdministratorAccess"
budget_alert_email      = "owner@example.com"
anomaly_monitor_arn     = "arn:aws:ce::123456789012:anomalymonitor/00000000-0000-0000-0000-000000000000"
# Stand-in for the built zip: only its hash is read.
cost_guard_zip = "tests/fixtures/cost-guard.zip"
