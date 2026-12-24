# Shared inputs for every tofu test of this stack, and for the prevent_destroy
# guard. Fakes only: the providers are mocked.
environment    = "dev"
aws_account_id = "123456789012"
region         = "us-east-1"
web_origins    = ["https://site.example.com"]
