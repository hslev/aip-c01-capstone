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
  mock_resource "aws_rds_cluster" {
    defaults = {
      arn                = "arn:aws:rds:us-east-1:123456789012:cluster:mock"
      master_user_secret = [{ secret_arn = "arn:aws:secretsmanager:us-east-1:123456789012:secret:mock", kms_key_id = "mock", secret_status = "active" }]
    }
  }
  mock_resource "aws_dynamodb_table" {
    defaults = { arn = "arn:aws:dynamodb:us-east-1:123456789012:table/idempotency" }
  }
  mock_resource "aws_cloudwatch_log_group" {
    defaults = { arn = "arn:aws:logs:us-east-1:123456789012:log-group:mock" }
  }
  mock_resource "aws_api_gateway_rest_api" {
    defaults = {
      id            = "mockapi"
      execution_arn = "arn:aws:execute-api:us-east-1:123456789012:mockapi"
    }
  }
}

# What the foundation stack would publish.
override_module {
  target = module.foundation
  outputs = {
    user_pool_id      = "us-east-1_mockpool"
    web_client_id     = "mock-web-client"
    machine_client_id = "mock-machine-client"
    auth_domain       = "auth.example.com"
    issuer            = "https://cognito-idp.us-east-1.amazonaws.com/us-east-1_mockpool"
  }
}

# Inputs: tests/terraform.tfvars (shared by every test file).

run "apply_then_cleanup_must_be_refused" {
  command = apply
}
