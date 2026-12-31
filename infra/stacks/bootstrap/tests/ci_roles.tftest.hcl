# Offline: GitHub OIDC trust and CI role rights, planned against a mocked
# AWS provider. Expected values come from the spec (#42 stories 61-62, #26,
# #29, #32), not from the stack's locals.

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
    defaults = { arn = "arn:aws:sns:us-east-1:123456789012:mock" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/mock" }
  }
  mock_resource "aws_iam_policy" {
    defaults = { arn = "arn:aws:iam::123456789012:policy/mock" }
  }
}

# Inputs: tests/terraform.tfvars (shared by every test file).

run "each_ci_role_trusts_only_its_own_github_environment" {
  command = plan

  assert {
    condition = alltrue([
      for role, env in {
        plan        = "dev-plan"
        apply       = "dev-apply"
        test_runner = "dev-test"
        } : anytrue([
          for s in data.aws_iam_policy_document.ci_trust[role].statement :
          s.effect == "Allow"
          && s.actions == toset(["sts:AssumeRoleWithWebIdentity"])
          && anytrue([
            for c in s.condition :
            c.test == "StringEquals"
            && c.variable == "token.actions.githubusercontent.com:sub"
            && c.values == tolist(["repo:hslev@314636875/aip-c01-capstone@1499851060:environment:${env}"])
          ])
          && anytrue([
            for c in s.condition :
            c.test == "StringEquals"
            && c.variable == "token.actions.githubusercontent.com:aud"
            && c.values == tolist(["sts.amazonaws.com"])
          ])
      ])
    ])
    error_message = "Each CI role must trust exactly the ID-based sub of its own GitHub environment (dev-plan, dev-apply, dev-test), with aud sts.amazonaws.com."
  }
}

run "plan_role_can_read_but_not_change_infrastructure" {
  command = plan

  # Read verbs, KMS use for reading state, the policy validator's analysis
  # calls, and the state lock: tofu plan takes the S3 lockfile, so it may
  # write and delete only *.tflock objects.
  assert {
    condition = alltrue(flatten([
      for s in data.aws_iam_policy_document.ci_plan.statement : [
        for a in s.actions :
        can(regex("^[a-z0-9-]+:(Get|List|Describe|View)", a))
        || contains(["kms:Decrypt", "kms:GenerateDataKey"], a)
        || contains(["access-analyzer:ValidatePolicy", "access-analyzer:CheckNoNewAccess"], a)
        || (
          contains(["s3:PutObject", "s3:DeleteObject"], a)
          && alltrue([for r in s.resources : endswith(r, ".tflock")])
        )
      ] if s.effect == "Allow"
    ]))
    error_message = "The plan role may only read; its only writes are the state lockfile (*.tflock)."
  }

  assert {
    condition     = aws_iam_role_policy.ci["plan"].role == "aip-c01-capstone-dev-ci-plan"
    error_message = "The plan role's read-only policy must be attached to the plan role."
  }
}

# The plan and apply jobs run the IAM Access Analyzer validator on the plan
# JSON (#61): ValidatePolicy blocks, CheckNoNewAccess is advisory.
run "plan_and_apply_roles_can_run_the_iam_policy_validator" {
  command = plan

  assert {
    condition = alltrue([
      for doc in [data.aws_iam_policy_document.ci_plan, data.aws_iam_policy_document.ci_apply] :
      length(setsubtract([
        "access-analyzer:ValidatePolicy",
        "access-analyzer:CheckNoNewAccess",
      ], flatten([for s in doc.statement : s.actions if s.effect == "Allow"]))) == 0
    ])
    error_message = "The plan and apply roles must be able to call access-analyzer:ValidatePolicy and CheckNoNewAccess."
  }
}

run "plan_and_apply_roles_can_refresh_the_spending_cap" {
  command = plan

  # tofu plan refreshes every resource the stack manages; without these reads
  # the CI plan of the budget and kill switch fails with AccessDenied.
  assert {
    condition = alltrue([
      for doc in [data.aws_iam_policy_document.ci_plan, data.aws_iam_policy_document.ci_apply] :
      length(setsubtract([
        "budgets:ViewBudget",
        "ce:GetAnomalyMonitors",
        "ce:GetAnomalySubscriptions",
        "sns:GetTopicAttributes",
        "sns:GetSubscriptionAttributes",
        "lambda:GetFunction",
        "lambda:GetPolicy",
        "logs:DescribeLogGroups",
        "kms:GetKeyPolicy",
        "iam:GetPolicy",
        "iam:GetPolicyVersion",
      ], flatten([for s in doc.statement : s.actions if s.effect == "Allow"]))) == 0
    ])
    error_message = "The plan and apply roles must be able to read the budget, anomaly monitor, topic, Lambda, log group, alerts key and cost-guard deny policy."
  }
}

run "apply_role_can_change_the_spending_cap" {
  command = plan

  # Distinct key ARNs, so the state-key assertion below can tell them apart.
  override_resource {
    target = aws_kms_key.state
    values = { arn = "arn:aws:kms:us-east-1:123456789012:key/state" }
  }
  override_resource {
    target = aws_kms_key.alerts
    values = { arn = "arn:aws:kms:us-east-1:123456789012:key/alerts" }
  }

  assert {
    condition = length(setsubtract([
      "budgets:ModifyBudget",
      "ce:CreateAnomalySubscription",
      "sns:CreateTopic",
      "sns:SetTopicAttributes",
      "sns:Subscribe",
      "lambda:CreateFunction",
      "lambda:UpdateFunctionCode",
      "lambda:AddPermission",
      "logs:CreateLogGroup",
      "logs:PutRetentionPolicy",
      "kms:PutKeyPolicy",
      ], flatten([
        for s in data.aws_iam_policy_document.ci_apply.statement : s.actions if s.effect == "Allow"
    ]))) == 0
    error_message = "The apply role must be able to create and update the budget, anomaly subscription, topic, Lambda, log group and alerts key."
  }

  # The per-service monitor is AWS's own (#57): CI may not create, change or delete it.
  assert {
    condition = length(setintersection(toset([
      "ce:CreateAnomalyMonitor",
      "ce:UpdateAnomalyMonitor",
      "ce:DeleteAnomalyMonitor",
      ]), toset(flatten([
        for s in data.aws_iam_policy_document.ci_apply.statement : s.actions if s.effect == "Allow"
    ])))) == 0
    error_message = "The apply role must not manage anomaly monitors; the stack only subscribes to AWS's default one."
  }

  # The state key stays out of CI's reach (#54): PutKeyPolicy only on the alerts key.
  assert {
    condition = alltrue([
      for s in data.aws_iam_policy_document.ci_apply.statement :
      !contains(s.resources, aws_kms_key.state.arn) if contains(s.actions, "kms:PutKeyPolicy")
    ])
    error_message = "The apply role must not be able to change the state key's policy."
  }
}

run "apply_role_cannot_lift_the_cost_guard_deny" {
  command = plan

  # #42 story 66, #63: the reset task is the only way back. The guard spares the
  # apply role, so it is explicitly denied detaching the managed deny policy
  # from any role, changing or deleting that policy, and the CostGuardDenied mark.
  assert {
    condition = anytrue([
      for s in data.aws_iam_policy_document.ci_apply.statement :
      s.effect == "Deny"
      && contains(s.actions, "iam:DetachRolePolicy")
      && contains(s.resources, "arn:aws:iam::123456789012:role/*")
      && anytrue([
        for c in s.condition :
        c.test == "ArnEquals"
        && c.variable == "iam:PolicyARN"
        && c.values == tolist(["arn:aws:iam::123456789012:policy/aip-c01-capstone-dev-cost-guard-deny-all"])
      ])
    ])
    error_message = "The apply role must be denied iam:DetachRolePolicy of the cost-guard deny policy on every role."
  }

  assert {
    condition = anytrue([
      for s in data.aws_iam_policy_document.ci_apply.statement :
      s.effect == "Deny"
      && length(setsubtract([
        "iam:CreatePolicyVersion",
        "iam:DeletePolicy",
        "iam:DeletePolicyVersion",
        "iam:SetDefaultPolicyVersion",
      ], s.actions)) == 0
      && contains(s.resources, "arn:aws:iam::123456789012:policy/aip-c01-capstone-dev-cost-guard-deny-all")
      && length(s.condition) == 0
    ])
    error_message = "The apply role must be denied changing or deleting the cost-guard deny policy."
  }

  assert {
    condition = anytrue([
      for s in data.aws_iam_policy_document.ci_apply.statement :
      s.effect == "Deny"
      && length(setsubtract(["iam:TagRole", "iam:UntagRole"], s.actions)) == 0
      && contains(s.resources, "arn:aws:iam::123456789012:role/*")
      && anytrue([
        for c in s.condition :
        c.test == "ForAnyValue:StringEquals"
        && c.variable == "aws:TagKeys"
        && c.values == tolist(["CostGuardDenied"])
      ])
    ])
    error_message = "The apply role must be denied adding or removing the CostGuardDenied tag."
  }
}

run "test_runner_can_invoke_and_touch_test_data_but_not_deploy" {
  command = plan

  # #29: invoke services and write or delete test-scoped data; no deploy or
  # stack-delete rights. Data-plane writes are allowed only under test-runs/.
  assert {
    condition = alltrue(flatten([
      for s in data.aws_iam_policy_document.ci_test_runner.statement : [
        for a in s.actions :
        can(regex("^[a-z0-9-]+:(Get|List|Describe|View)", a))
        || contains([
          "lambda:InvokeFunction",
          "states:StartExecution",
          "states:StartSyncExecution",
          "states:StopExecution",
          # Cloud tests sign in as test users (#111).
          "cognito-idp:AdminInitiateAuth",
          # Evals and cloud tests work as the agent and as the Policy search, and have
          # Bedrock judge a run (#173, #176); the next assertion holds what they reach.
          "sts:AssumeRole",
          "bedrock:CreateEvaluationJob",
          "bedrock:StopEvaluationJob",
          "iam:PassRole",
        ], a)
        || (
          contains(["s3:PutObject", "s3:PutObjectTagging", "s3:DeleteObject"], a)
          && alltrue([for r in s.resources : endswith(r, "/test-runs/*")])
        )
      ] if s.effect == "Allow"
    ]))
    error_message = "The test-runner may only read, invoke, and write or delete test-runs/ data."
  }

  # Each of these could reach far more than evals need. The two roles trust the
  # test-runner too, and neither can reach a Claim.
  assert {
    condition = {
      for s in data.aws_iam_policy_document.ci_test_runner.statement : s.sid => { actions = s.actions, resources = s.resources }
      if length(setintersection(s.actions, ["sts:AssumeRole", "iam:PassRole"])) > 0 || anytrue([for a in s.actions : startswith(a, "bedrock:")])
      } == {
      BecomeEvalRoles = {
        actions = toset(["sts:AssumeRole"])
        resources = toset([
          "arn:aws:iam::123456789012:role/aip-c01-capstone-dev-claims-handling-agent",
          "arn:aws:iam::123456789012:role/aip-c01-capstone-dev-claims-handling-search-policy",
        ])
      }
      StartJudge = {
        actions   = toset(["bedrock:CreateEvaluationJob"])
        resources = toset(["arn:aws:bedrock:us-east-1::foundation-model/amazon.nova-pro-v1:0"])
      }
      WatchJudge = {
        actions   = toset(["bedrock:GetEvaluationJob", "bedrock:StopEvaluationJob"])
        resources = toset(["arn:aws:bedrock:us-east-1:123456789012:evaluation-job/*"])
      }
      PassJudgeRole = {
        actions   = toset(["iam:PassRole"])
        resources = toset(["arn:aws:iam::123456789012:role/aip-c01-capstone-dev-claims-handling-evaluation"])
      }
    }
    error_message = "The test-runner may become only the two roles that evals run under, and have Nova Pro judge a run."
  }

  # The review's cloud test finds its Claim's run in the list (#113).
  assert {
    condition = [
      for s in data.aws_iam_policy_document.ci_test_runner.statement : s.resources
      if contains(s.actions, "states:ListExecutions")
    ] == [toset(["arn:aws:states:us-east-1:123456789012:stateMachine:aip-c01-capstone-dev-*"])]
    error_message = "The test-runner must list the runs of this project's state machines, and no others."
  }

  # The pipeline's cloud test reads its Redacted Copy (#115).
  assert {
    condition = toset(flatten([
      for s in data.aws_iam_policy_document.ci_test_runner.statement : s.resources if contains(s.actions, "s3:GetObject")
      ])) == toset([
      "arn:aws:s3:::aip-c01-capstone-dev-*/test-runs/*",
      "arn:aws:s3:::aip-c01-capstone-dev-claims-intake-*/redacted/*",
    ])
    error_message = "Of a Policyholder's files the test-runner may read the redacted copies only."
  }

  # A cloud test finds a request's trace by its claim_id (#170). Summaries only: whole
  # traces need xray:BatchGetTraces.
  assert {
    condition = [
      for a in flatten([for s in data.aws_iam_policy_document.ci_test_runner.statement : s.actions]) : a if startswith(a, "xray:")
    ] == ["xray:GetTraceSummaries"]
    error_message = "The test-runner must be able to search for traces, and nothing else in X-Ray."
  }

  assert {
    condition     = aws_iam_role_policy.ci["test_runner"].role == "aip-c01-capstone-dev-ci-test-runner"
    error_message = "The test-runner policy must be attached to the test-runner role."
  }
}

run "ci_policies_name_every_action_and_constrain_pass_role" {
  command = plan

  assert {
    condition = alltrue(flatten([
      for doc in [
        data.aws_iam_policy_document.ci_plan,
        data.aws_iam_policy_document.ci_apply,
        data.aws_iam_policy_document.ci_test_runner,
        ] : [
        for s in doc.statement : [
          for a in s.actions : !strcontains(a, "*")
        ]
      ]
    ]))
    error_message = "CI policies must not use * in actions (#32)."
  }

  assert {
    condition = alltrue(flatten([
      for doc in [
        data.aws_iam_policy_document.ci_plan,
        data.aws_iam_policy_document.ci_apply,
        data.aws_iam_policy_document.ci_test_runner,
        ] : [
        for s in doc.statement : anytrue([
          for c in s.condition : c.variable == "iam:PassedToService"
        ]) if contains(s.actions, "iam:PassRole")
      ]
    ]))
    error_message = "Every iam:PassRole must be constrained by iam:PassedToService (#32)."
  }
}

run "apply_role_can_manage_the_state_bucket_lifecycle_rule" {
  command = plan

  # #65: without it, CI's apply of the lifecycle rule fails with AccessDenied.
  assert {
    condition = anytrue([
      for s in data.aws_iam_policy_document.ci_apply.statement :
      s.effect == "Allow"
      && contains(s.actions, "s3:PutLifecycleConfiguration")
      && contains(s.resources, "arn:aws:s3:::aip-c01-capstone-dev-tfstate-123456789012")
    ])
    error_message = "The apply role must be able to put the state bucket's lifecycle configuration."
  }
}
