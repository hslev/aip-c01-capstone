# IAM counts a policy's characters without white space: 6,144 for a managed policy. No
# other gate would notice before apply. The provider is real, because a mock has no
# JSON; planning only these documents calls no AWS API.

provider "aws" {
  region                      = "us-east-1"
  access_key                  = "offline"
  secret_key                  = "offline"
  skip_credentials_validation = true
  skip_metadata_api_check     = true
  skip_requesting_account_id  = true
}

run "every_ci_policy_fits" {
  command = plan

  plan_options {
    target = [data.aws_iam_policy_document.ci_stack]
  }

  assert {
    condition = alltrue([
      for name, doc in data.aws_iam_policy_document.ci_stack : length(jsonencode(jsondecode(doc.json))) <= 6144
    ])
    error_message = "Split a policy that is too long: ${jsonencode({
      for name, doc in data.aws_iam_policy_document.ci_stack : name => length(jsonencode(jsondecode(doc.json)))
    })}"
  }
}
