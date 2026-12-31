# Offline: where the stacks' alarms go (#105, #112), planned against a mocked provider.

mock_provider "aws" {
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{}" }
  }
  mock_data "aws_bedrock_foundation_model_agreement_offers" {
    defaults = { offers = [{ offer_id = "offer-mock", offer_token = "mock", term_details = [] }] }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/mock" }
  }
  mock_resource "aws_iam_policy" {
    defaults = { arn = "arn:aws:iam::123456789012:policy/mock" }
  }
  mock_resource "aws_lambda_function" {
    defaults = { arn = "arn:aws:lambda:us-east-1:123456789012:function:mock" }
  }
}

override_resource {
  target = aws_sns_topic.ops_alarm
  values = { arn = "arn:aws:sns:us-east-1:123456789012:aip-c01-capstone-dev-ops-alarm" }
}

override_resource {
  target = aws_sns_topic.budget_alarm
  values = { arn = "arn:aws:sns:us-east-1:123456789012:aip-c01-capstone-dev-budget-alarm" }
}

# Inputs: tests/terraform.tfvars (shared by every test file).

run "an_alarm_emails_the_owner_and_starts_nothing" {
  command = plan

  assert {
    condition = (
      aws_sns_topic.ops_alarm.name == "aip-c01-capstone-dev-ops-alarm"
      && aws_sns_topic_subscription.ops_alarm_owner.topic_arn == aws_sns_topic.ops_alarm.arn
      && aws_sns_topic_subscription.ops_alarm_owner.protocol == "email"
      && nonsensitive(aws_sns_topic_subscription.ops_alarm_owner.endpoint) == "owner@example.com"
    )
    error_message = "The ops-alarm topic must email the existing alert address."
  }

  assert {
    condition     = aws_sns_topic_subscription.cost_guard.topic_arn == "arn:aws:sns:us-east-1:123456789012:aip-c01-capstone-dev-budget-alarm"
    error_message = "The kill switch must not listen to the ops-alarm topic."
  }
}

# Any message there fires the kill switch.
run "no_alarm_can_publish_to_budget_alarm" {
  command = plan

  assert {
    condition = toset(flatten([
      for s in data.aws_iam_policy_document.budget_alarm_topic.statement : [for p in s.principals : p.identifiers]
    ])) == toset(["budgets.amazonaws.com"])
    error_message = "Only AWS Budgets may publish to the kill-switch topic."
  }

  assert {
    condition = (
      one(data.aws_iam_policy_document.ops_alarm_topic.statement).resources == toset(["arn:aws:sns:us-east-1:123456789012:aip-c01-capstone-dev-ops-alarm"])
      && toset(flatten([for c in one(data.aws_iam_policy_document.ops_alarm_topic.statement).condition : c.values])) == toset([
        "123456789012", "arn:aws:cloudwatch:us-east-1:123456789012:alarm:aip-c01-capstone-dev-*",
      ])
    )
    error_message = "This project's alarms may publish to ops-alarm, and nothing else may."
  }
}

# Without the key an alarm changes state and its email silently never leaves.
run "alarms_can_use_the_topics_key" {
  command = plan

  assert {
    condition = anytrue([
      for s in data.aws_iam_policy_document.alerts_key.statement :
      s.actions == toset(["kms:Decrypt", "kms:GenerateDataKey*"])
      && anytrue([for p in s.principals : p.identifiers == toset(["cloudwatch.amazonaws.com"])])
      && one(s.condition).values == tolist(["123456789012"])
    ])
    error_message = "CloudWatch must be able to encrypt for the topic, for this account's alarms only."
  }

  assert {
    condition     = aws_sns_topic.ops_alarm.kms_master_key_id == aws_kms_key.alerts.arn
    error_message = "The topic must be encrypted with the alerts key."
  }
}

run "the_topic_is_published_for_the_other_stacks" {
  command = plan

  assert {
    condition = { for p in aws_ssm_parameter.contract : p.name => p.insecure_value } == {
      "/aip-c01-capstone/dev/bootstrap/ops-alarm-topic-arn" = "arn:aws:sns:us-east-1:123456789012:aip-c01-capstone-dev-ops-alarm"
    }
    error_message = "modules/bootstrap-contract reads exactly these parameters."
  }
}

run "cost_guard_is_the_one_function_without_tracing" {
  command = plan

  assert {
    condition     = module.cost_guard.tracing_mode == "PassThrough" && length(coalesce(module.cost_guard.layers, [])) == 0
    error_message = "The kill switch must not depend on a layer."
  }
}
