# Shared inputs for every tofu test of this stack: tofu test loads this file
# for tests/*.tftest.hcl, and the prevent_destroy guard passes it to
# tests/destroy_guard/ with -var-file. Fakes only: the providers are mocked.
environment    = "dev"
aws_account_id = "123456789012"
region         = "us-east-1"
