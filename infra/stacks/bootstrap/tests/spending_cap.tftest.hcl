# Offline: the $30 budget and the cost-guard kill switch (#37, #42 stories
# 64-66), planned against a mocked AWS provider. Expected values come from the
# spec, not from the stack's locals.

mock_provider "aws" {
  # aws_iam_role_policy validates its JSON at plan; a mocked random string
  # fails that. Assertions read the documents' statements, not this JSON.
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{}" }
  }
  mock_data "aws_bedrock_foundation_model_agreement_offers" {
    defaults = { offers = [{ offer_id = "offer-mock", offer_token = "mock", term_details = [] }] }
  }
  # Attributes the provider validates as ARNs need ARN-shaped mock values.
  mock_resource "aws_sns_topic" {
    defaults = { arn = "arn:aws:sns:us-east-1:123456789012:aip-c01-capstone-dev-budget-alarm" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/mock" }
  }
  mock_resource "aws_iam_policy" {
    defaults = { arn = "arn:aws:iam::123456789012:policy/mock" }
  }
  mock_resource "aws_lambda_function" {
    defaults = { arn = "arn:aws:lambda:us-east-1:123456789012:function:aip-c01-capstone-dev-cost-guard" }
  }
}

# Inputs: tests/terraform.tfvars (shared by every test file).

run "budget_caps_monthly_cost_at_30_usd" {
  command = plan

  assert {
    condition = (
      aws_budgets_budget.monthly.budget_type == "COST"
      && aws_budgets_budget.monthly.time_unit == "MONTHLY"
      && tonumber(aws_budgets_budget.monthly.limit_amount) == 30
      && aws_budgets_budget.monthly.limit_unit == "USD"
    )
    error_message = "The account budget must be a $30/month COST budget."
  }
}

# AWS subtracts both by default, so credits that cover the bill would hide the
# spend from the emails and the kill switch (#168).
run "budget_counts_usage_before_credits_and_refunds" {
  command = plan

  assert {
    condition = (
      one(aws_budgets_budget.monthly.cost_types).include_credit == false
      && one(aws_budgets_budget.monthly.cost_types).include_refund == false
    )
    error_message = "The budget must leave credits and refunds out, so it measures usage before credits."
  }
}

run "budget_emails_at_50_and_80_percent_actual_and_100_percent_forecast" {
  command = plan

  assert {
    condition = alltrue([
      for want in [
        { type = "ACTUAL", threshold = 50 },
        { type = "ACTUAL", threshold = 80 },
        { type = "FORECASTED", threshold = 100 },
        ] : anytrue([
          for n in aws_budgets_budget.monthly.notification :
          n.notification_type == want.type
          && n.threshold == want.threshold
          && n.threshold_type == "PERCENTAGE"
          && n.comparison_operator == "GREATER_THAN"
          && contains(n.subscriber_email_addresses, "owner@example.com")
      ])
    ])
    error_message = "The budget must email the owner at 50 % and 80 % of actual and 100 % of forecast spend."
  }
}

run "budget_at_100_percent_actual_notifies_the_kill_switch_topic" {
  command = plan

  assert {
    condition = anytrue([
      for n in aws_budgets_budget.monthly.notification :
      n.notification_type == "ACTUAL"
      && n.threshold == 100
      && n.threshold_type == "PERCENTAGE"
      && contains(n.subscriber_sns_topic_arns, aws_sns_topic.budget_alarm.arn)
    ])
    error_message = "At 100 % of actual spend the budget must notify the kill-switch SNS topic."
  }

  assert {
    condition = anytrue([
      for s in data.aws_iam_policy_document.budget_alarm_topic.statement :
      s.effect == "Allow"
      && s.actions == toset(["SNS:Publish"])
      && anytrue([for p in s.principals : p.type == "Service" && contains(p.identifiers, "budgets.amazonaws.com")])
    ])
    error_message = "The topic policy must let AWS Budgets publish to the kill-switch topic."
  }
}

# AWS creates one per-service monitor in every account and allows no second
# one, so the stack subscribes to it instead of creating its own.
run "cost_anomalies_from_the_accounts_service_monitor_are_emailed_to_the_owner" {
  command = plan

  assert {
    condition = (
      aws_ce_anomaly_subscription.owner.monitor_arn_list == tolist(["arn:aws:ce::123456789012:anomalymonitor/00000000-0000-0000-0000-000000000000"])
      && anytrue([
        for s in aws_ce_anomaly_subscription.owner.subscriber :
        s.type == "EMAIL" && s.address == "owner@example.com"
      ])
    )
    error_message = "Anomalies from the account's service monitor must be emailed to the owner."
  }
}

run "budget_alarm_topic_invokes_cost_guard" {
  command = plan

  assert {
    condition = (
      aws_sns_topic_subscription.cost_guard.protocol == "lambda"
      && aws_sns_topic_subscription.cost_guard.topic_arn == aws_sns_topic.budget_alarm.arn
      && aws_sns_topic_subscription.cost_guard.endpoint == module.cost_guard.function_arn
    )
    error_message = "The kill-switch topic must deliver to the cost-guard Lambda."
  }

  assert {
    condition = (
      aws_lambda_permission.cost_guard_from_budget_alarm.principal == "sns.amazonaws.com"
      && aws_lambda_permission.cost_guard_from_budget_alarm.action == "lambda:InvokeFunction"
      && aws_lambda_permission.cost_guard_from_budget_alarm.function_name == module.cost_guard.function_name
      && aws_lambda_permission.cost_guard_from_budget_alarm.source_arn == aws_sns_topic.budget_alarm.arn
    )
    error_message = "Only the kill-switch topic may invoke cost-guard."
  }
}

run "cost_guard_runs_the_built_handler" {
  command = plan

  assert {
    condition = (
      module.cost_guard.function_name == "aip-c01-capstone-dev-cost-guard"
      && module.cost_guard.handler == "cost_guard.entrypoints.handler.handler"
      && module.cost_guard.runtime == "python3.14"
      && module.cost_guard.architectures == tolist(["arm64"])
      && module.cost_guard.source_code_hash == filebase64sha256("tests/fixtures/cost-guard.zip")
    )
    error_message = "cost-guard must run cost_guard.entrypoints.handler.handler from the built zip on python3.14/arm64 (#55)."
  }
}

run "cost_guard_spares_the_deploy_roles_and_itself" {
  command = plan

  # #37: every Project-tagged role is denied except the bootstrap deploy roles
  # (plan, apply) and the guard itself. The test-runner deploys nothing and
  # runs paid workloads (evals), so it is denied too.
  assert {
    condition = (
      module.cost_guard.environment_variables["COST_GUARD_PROJECT"] == "aip-c01-capstone"
      && toset(jsondecode(module.cost_guard.environment_variables["COST_GUARD_EXCLUDED_ROLES"])) == toset([
        "aip-c01-capstone-dev-ci-plan",
        "aip-c01-capstone-dev-ci-apply",
        "aip-c01-capstone-dev-cost-guard",
      ])
    )
    error_message = "cost-guard must match the Project tag and exclude exactly the plan, apply and cost-guard roles."
  }

  # The tag the apply role's Deny statements key on (ci_roles.tftest.hcl).
  assert {
    condition     = module.cost_guard.environment_variables["COST_GUARD_DENIED_TAG_KEY"] == "CostGuardDenied"
    error_message = "cost-guard must mark denied roles with the CostGuardDenied tag the apply role is denied."
  }

  assert {
    condition     = module.cost_guard.role_name == "aip-c01-capstone-dev-cost-guard"
    error_message = "The excluded cost-guard role name must be the guard's actual role."
  }
}

# #63: the deny is one managed policy the stack owns, so the guard's rights can
# name its ARN instead of letting it write any policy text.
run "cost_guard_attaches_the_stacks_deny_all_policy" {
  command = plan

  assert {
    condition = (
      aws_iam_policy.cost_guard_deny_all.name == "aip-c01-capstone-dev-cost-guard-deny-all"
      && length(data.aws_iam_policy_document.cost_guard_deny_all.statement) == 1
      && alltrue([
        for s in data.aws_iam_policy_document.cost_guard_deny_all.statement :
        s.effect == "Deny" && s.actions == toset(["*"]) && s.resources == toset(["*"])
      ])
    )
    error_message = "The stack must own aip-c01-capstone-dev-cost-guard-deny-all, a single Deny on every action and resource."
  }

  assert {
    condition     = module.cost_guard.environment_variables["COST_GUARD_DENY_POLICY_ARN"] == "arn:aws:iam::123456789012:policy/aip-c01-capstone-dev-cost-guard-deny-all"
    error_message = "cost-guard must be told the deny policy's ARN."
  }
}

run "cost_guard_may_only_attach_or_detach_the_deny_policy" {
  command = plan

  # ListRoles (no resource-level support), ListRoleTags and ListRolePolicies
  # (the legacy inline deny check on reset), Attach/DetachRolePolicy of the
  # deny policy, and Tag/UntagRole for the CostGuardDenied mark. No policy
  # writes: PutRolePolicy could grant a project role anything. UpdateMacieSession
  # pauses and resumes Macie (#120); DisableMacie would delete its findings.
  assert {
    condition = toset(flatten([
      for s in data.aws_iam_policy_document.cost_guard.statement : s.actions if s.effect == "Allow"
      ])) == toset([
      "iam:ListRoles",
      "iam:ListRoleTags",
      "iam:ListRolePolicies",
      "iam:AttachRolePolicy",
      "iam:DetachRolePolicy",
      "iam:TagRole",
      "iam:UntagRole",
      "macie2:UpdateMacieSession",
    ])
    error_message = "cost-guard's policy must grant exactly iam:ListRoles, ListRoleTags, ListRolePolicies, AttachRolePolicy, DetachRolePolicy, TagRole, UntagRole and macie2:UpdateMacieSession."
  }

  assert {
    condition = length(setintersection(
      ["iam:PutRolePolicy", "iam:DeleteRolePolicy"],
      flatten([for s in data.aws_iam_policy_document.cost_guard.statement : s.actions]),
    )) == 0
    error_message = "cost-guard must hold no iam:PutRolePolicy or iam:DeleteRolePolicy."
  }

  assert {
    condition = alltrue([
      for s in data.aws_iam_policy_document.cost_guard.statement : anytrue([
        for c in s.condition :
        c.test == "ArnEquals"
        && c.variable == "iam:PolicyARN"
        && c.values == tolist(["arn:aws:iam::123456789012:policy/aip-c01-capstone-dev-cost-guard-deny-all"])
      ]) if length(setintersection(s.actions, ["iam:AttachRolePolicy", "iam:DetachRolePolicy"])) > 0
    ])
    error_message = "cost-guard may attach or detach only the deny policy (iam:PolicyARN condition)."
  }

  assert {
    condition = alltrue(flatten([
      for s in data.aws_iam_policy_document.cost_guard.statement : [
        for r in s.resources : r == "arn:aws:iam::123456789012:role/*"
      ] if length(setsubtract(s.actions, ["iam:ListRoles", "macie2:UpdateMacieSession"])) > 0
    ]))
    error_message = "cost-guard's role actions must be limited to this account's roles."
  }

  # Changes only ever land on the project's own roles, whatever their name.
  assert {
    condition = alltrue([
      for s in data.aws_iam_policy_document.cost_guard.statement : anytrue([
        for c in s.condition :
        c.test == "StringEquals"
        && c.variable == "aws:ResourceTag/Project"
        && c.values == tolist(["aip-c01-capstone"])
      ]) if length(setintersection(s.actions, ["iam:AttachRolePolicy", "iam:DetachRolePolicy", "iam:TagRole", "iam:UntagRole"])) > 0
    ])
    error_message = "cost-guard may change a role only when it carries Project=aip-c01-capstone."
  }
}

run "anomaly_monitor_arn_must_name_an_anomaly_monitor" {
  command = plan

  # A subscription ARN, the likeliest wrong paste from get-anomaly-subscriptions.
  variables {
    anomaly_monitor_arn = "arn:aws:ce::123456789012:anomalysubscription/00000000-0000-0000-0000-000000000000"
  }

  expect_failures = [var.anomaly_monitor_arn]
}

run "anomaly_monitor_arn_must_belong_to_the_target_account" {
  command = plan

  # Another account's monitor: the subscription would watch the wrong bill.
  variables {
    anomaly_monitor_arn = "arn:aws:ce::210987654321:anomalymonitor/00000000-0000-0000-0000-000000000000"
  }

  expect_failures = [var.anomaly_monitor_arn]
}
