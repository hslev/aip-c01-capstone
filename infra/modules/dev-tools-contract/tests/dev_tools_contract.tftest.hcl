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
# (stacks/dev-tools) pins the same ones.
run "reads_what_dev_tools_publishes" {
  command = plan

  assert {
    condition = toset([for parameter in data.aws_ssm_parameter.contract : parameter.name]) == toset([
      "/aip-c01-capstone/dev/dev-tools/api-domain",
      "/aip-c01-capstone/dev/dev-tools/api-stage",
    ])
    error_message = "The module must read exactly the parameters the dev-tools stack writes."
  }

  assert {
    condition     = !issensitive(output.api_domain) && output.api_domain == "published-value"
    error_message = "Contract values are public and must stay readable in plans."
  }
}
