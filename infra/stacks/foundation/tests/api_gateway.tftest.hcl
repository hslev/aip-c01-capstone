# Offline: every run plans against a mocked AWS provider, so no credentials
# and no AWS calls are needed.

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

run "every_api_of_the_account_can_write_access_logs" {
  command = plan

  assert {
    condition     = aws_api_gateway_account.this.cloudwatch_role_arn == aws_iam_role.api_gateway_logs.arn
    error_message = "The account must have the logging role, or creating a stage with access logs fails."
  }

  assert {
    condition     = one(one(data.aws_iam_policy_document.api_gateway_assume.statement).principals).identifiers == toset(["apigateway.amazonaws.com"])
    error_message = "Only API Gateway may assume the logging role."
  }

  # Those of AWS's own AmazonAPIGatewayPushToCloudWatchLogs. Its documentation names no
  # smaller set, and it checks the role for them when the account gets it.
  assert {
    condition = one(data.aws_iam_policy_document.api_gateway_logs.statement).actions == toset([
      "logs:CreateLogGroup",
      "logs:CreateLogStream",
      "logs:DescribeLogGroups",
      "logs:DescribeLogStreams",
      "logs:FilterLogEvents",
      "logs:GetLogEvents",
      "logs:PutLogEvents",
    ])
    error_message = "API Gateway refuses a logging role that lacks one of these rights."
  }
}
