# Offline: Transaction Search, which every trace of the account comes under (#170),
# planned against a mocked AWS provider. Whether X-Ray accepts the policy and AWS makes
# the log group shows only on a real apply; claims-handling-api's `cloud` test then looks
# for a trace.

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
  mock_data "aws_cloudwatch_log_groups" {
    defaults = { log_group_names = [] }
  }
}

# Inputs: tests/terraform.tfvars (shared by every test file).

run "every_trace_goes_to_cloudwatch_and_stays_searchable" {
  command = plan

  assert {
    condition     = aws_xray_trace_segment_destination.this.destination == "CloudWatchLogs"
    error_message = "AgentCore delivers its traces only with Transaction Search on (ADR 0002)."
  }

  assert {
    condition = (
      aws_xray_indexing_rule.default.name == "Default"
      && one(one(aws_xray_indexing_rule.default.rule).probabilistic).desired_sampling_percentage == 100
    )
    error_message = "A trace that isn't indexed can't be found by its claim_id."
  }
}

run "only_this_accounts_x_ray_may_write_the_spans" {
  command = plan

  assert {
    condition = (
      one(data.aws_iam_policy_document.spans_delivery.statement).actions == toset(["logs:PutLogEvents"])
      && one(one(data.aws_iam_policy_document.spans_delivery.statement).principals).identifiers == toset(["xray.amazonaws.com"])
      && one(data.aws_iam_policy_document.spans_delivery.statement).resources == toset([
        "arn:aws:logs:us-east-1:123456789012:log-group:aws/spans:*",
        "arn:aws:logs:us-east-1:123456789012:log-group:/aws/application-signals/data:*",
      ])
    )
    error_message = "X-Ray needs to write to the two log groups AWS documents, and to nothing else."
  }

  assert {
    condition = {
      for c in one(data.aws_iam_policy_document.spans_delivery.statement).condition : c.variable => one(c.values)
      } == {
      "aws:SourceAccount" = "123456789012"
      "aws:SourceArn"     = "arn:aws:xray:us-east-1:123456789012:*"
    }
    error_message = "Another account's X-Ray must not write here."
  }
}

# Only AWS can create a log group whose name starts with `aws/`. The next apply imports it,
# which `tofu test` can't do with a mocked provider, so nothing here checks its 30 days.
run "the_first_apply_does_not_try_to_create_the_span_log_group" {
  command = plan

  assert {
    condition     = length(aws_cloudwatch_log_group.spans) == 0
    error_message = "CreateLogGroup refuses the name, so the apply that turns Transaction Search on would fail."
  }
}
