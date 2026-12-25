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
# (stacks/claims-handling) pins the same ones.
run "reads_what_claims_handling_publishes" {
  command = plan

  assert {
    condition = toset([for parameter in data.aws_ssm_parameter.contract : parameter.name]) == toset([
      "/aip-c01-capstone/dev/claims-handling/api-domain",
      "/aip-c01-capstone/dev/claims-handling/api-stage",
      "/aip-c01-capstone/dev/claims-handling/socket-domain",
      "/aip-c01-capstone/dev/claims-handling/socket-stage",
      "/aip-c01-capstone/dev/claims-handling/upload-origin",
    ])
    error_message = "The module must read exactly the parameters the claims-handling stack writes."
  }

  assert {
    condition     = !issensitive(output.api_domain) && output.api_domain == "published-value"
    error_message = "Contract values are public and must stay readable in plans."
  }
}
