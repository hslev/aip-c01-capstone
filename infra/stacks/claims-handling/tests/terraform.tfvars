# Shared inputs for every tofu test of this stack. Fakes only: the providers are
# mocked.
environment    = "dev"
aws_account_id = "123456789012"
region         = "us-east-1"
# Stand-in for the built zips: only its hash is read.
pipeline_zip = "tests/fixtures/lambda.zip"
api_zip      = "tests/fixtures/lambda.zip"
live_zip     = "tests/fixtures/lambda.zip"
# The permission set of the owner's SSO role; a real one has a random suffix.
sso_permission_set_name = "AdministratorAccess"
