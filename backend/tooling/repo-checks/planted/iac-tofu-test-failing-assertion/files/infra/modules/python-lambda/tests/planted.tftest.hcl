mock_provider "aws" {
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{}" }
  }
}

variables {
  name        = "aip-c01-capstone-dev-planted"
  handler     = "planted.handler"
  artifact    = { filename = "dist/planted.zip", source_code_hash = "c3RhbmQtaW4=" }
  policy_json = "{}"
}

run "planted_retention_promise" {
  command = plan

  assert {
    condition     = aws_cloudwatch_log_group.this.retention_in_days == 7
    error_message = "Planted: expects a retention the module does not have."
  }
}
