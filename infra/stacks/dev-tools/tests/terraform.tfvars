# Shared inputs for every tofu test of this stack. Fakes only: the providers are
# mocked.
environment    = "dev"
aws_account_id = "123456789012"
region         = "us-east-1"
# Stand-in for the built zip: only its hash is read.
persona_tokens_zip = "tests/fixtures/lambda.zip"
