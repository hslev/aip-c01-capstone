# Offline: the parameters come from a mocked provider.

mock_provider "aws" {
  mock_data "aws_ssm_parameter" {
    defaults = { insecure_value = "published-value" }
  }
}

variables {
  project     = "aip-c01-capstone"
  environment = "dev"
}

# The paths are the interface between the two stacks: the producer's test
# (stacks/foundation) pins the same six.
run "reads_what_foundation_publishes" {
  command = plan

  assert {
    condition = toset([for parameter in data.aws_ssm_parameter.contract : parameter.name]) == toset([
      "/aip-c01-capstone/dev/foundation/user-pool-id",
      "/aip-c01-capstone/dev/foundation/web-client-id",
      "/aip-c01-capstone/dev/foundation/machine-client-id",
      "/aip-c01-capstone/dev/foundation/auth-domain",
      "/aip-c01-capstone/dev/foundation/issuer",
      "/aip-c01-capstone/dev/foundation/ops-alarm-topic-arn",
    ])
    error_message = "The module must read exactly the parameters the foundation stack writes."
  }

  # A sensitive output would hide the web stack's CSP and config from every plan.
  assert {
    condition     = !issensitive(output.user_pool_id) && output.user_pool_id == "published-value"
    error_message = "Contract values are public and must stay readable in plans."
  }
}
