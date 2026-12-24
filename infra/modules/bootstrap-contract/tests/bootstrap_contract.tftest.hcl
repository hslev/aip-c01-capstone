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

# The path is the interface between the two stacks: the producer's test
# (stacks/bootstrap) pins the same one.
run "reads_what_bootstrap_publishes" {
  command = plan

  assert {
    condition     = toset([for parameter in data.aws_ssm_parameter.contract : parameter.name]) == toset(["/aip-c01-capstone/dev/bootstrap/ops-alarm-topic-arn"])
    error_message = "The module must read exactly the parameters the bootstrap stack writes."
  }

  assert {
    condition     = !issensitive(output.ops_alarm_topic_arn) && output.ops_alarm_topic_arn == "published-value"
    error_message = "The topic must stay readable in plans."
  }
}
