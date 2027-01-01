# Offline: what CI may do with the stacks after bootstrap, planned against a mocked
# AWS provider. Expected values come from the spec (#107) and ticket #111, not from the
# stack's locals.

mock_provider "aws" {
  # aws_iam_policy validates its JSON at plan; a mocked random string fails that.
  # Assertions read the documents' statements, not this JSON.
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

run "ci_never_reads_business_data_or_a_password" {
  command = plan

  assert {
    condition = alltrue(flatten([
      for doc in concat(
        [data.aws_iam_policy_document.ci_plan, data.aws_iam_policy_document.ci_apply],
        values(data.aws_iam_policy_document.ci_stack),
        ) : [
        for s in doc.statement : [
          for a in s.actions :
          !startswith(a, "rds-data:")
          && !contains(["secretsmanager:GetSecretValue", "athena:StartQueryExecution", "dynamodb:GetItem", "dynamodb:Scan", "dynamodb:Query", "sqs:ReceiveMessage"], a)
        ]
      ]
    ]))
    error_message = "The plan and apply roles must not read a database, a queue, a table or a secret (#107)."
  }

  # Objects: OpenTofu's state and the public site's files, and nothing else.
  assert {
    condition = alltrue(flatten([
      for doc in concat(
        [data.aws_iam_policy_document.ci_plan, data.aws_iam_policy_document.ci_apply],
        values(data.aws_iam_policy_document.ci_stack),
        ) : [
        for s in doc.statement : [
          for r in s.resources :
          startswith(r, "arn:aws:s3:::aip-c01-capstone-dev-tfstate-123456789012/")
          || r == "arn:aws:s3:::aip-c01-capstone-dev-web-site-123456789012/*"
        ] if anytrue([for a in s.actions : can(regex("^s3:(Get|Put|Delete)Object", a))])
      ]
    ]))
    error_message = "CI must not touch an object of the intake bucket, the lake or Athena's results."
  }

  assert {
    condition = alltrue(flatten([
      for doc in values(data.aws_iam_policy_document.ci_stack) : [
        for s in doc.statement : [
          for r in s.resources :
          contains(["bootstrap", "foundation", "claims-handling", "dev-tools", "web"], split("/", trimprefix(r, "arn:aws:ssm:us-east-1:123456789012:parameter/aip-c01-capstone/dev/"))[0])
        ] if contains(s.actions, "ssm:GetParameter") || contains(s.actions, "ssm:PutParameter")
      ]
    ]))
    error_message = "CI may use the stacks' contracts only: evals/ and personas/ hold the test users' passwords."
  }
}

# The dev-tools stack has no policies of its own: its other resources are of kinds and
# names that foundation and claims-handling need already.
run "ci_can_publish_the_dev_tools_contract" {
  command = plan

  assert {
    condition = alltrue([
      for action in ["ssm:GetParameter", "ssm:PutParameter"] : contains(flatten([
        for doc in values(data.aws_iam_policy_document.ci_stack) : [
          for s in doc.statement : s.resources if contains(s.actions, action)
        ]
      ]), "arn:aws:ssm:us-east-1:123456789012:parameter/aip-c01-capstone/dev/dev-tools/*")
    ])
    error_message = "CI must write the dev-tools stack's contract and read it for the web stack."
  }
}

run "ci_finds_the_intake_bucket_whatever_its_name_ends_in" {
  command = plan

  assert {
    condition = alltrue([
      for action in ["s3:GetBucketPolicy", "s3:CreateBucket", "s3:PutBucketCORS"] : contains(flatten([
        for doc in values(data.aws_iam_policy_document.ci_stack) : [
          for s in doc.statement : s.resources if contains(s.actions, action)
        ]
      ]), "arn:aws:s3:::aip-c01-capstone-dev-claims-intake-*")
    ])
    error_message = "The bucket's name is public on the site, so CI's rights must not depend on the account id in it."
  }
}

# The same names are in claims-handling's tests (names.tftest.hcl): change both.
run "ci_manages_the_claims_database_under_its_real_name" {
  command = plan

  assert {
    condition = alltrue(flatten([
      for action in ["rds:DescribeDBClusters", "rds:CreateDBCluster"] : [
        for name in ["cluster:aip-c01-capstone-dev-claims-handling", "db:aip-c01-capstone-dev-claims-handling-*"] : contains(flatten([
          for doc in values(data.aws_iam_policy_document.ci_stack) : [
            for s in doc.statement : s.resources if contains(s.actions, action)
          ]
        ]), "arn:aws:rds:us-east-1:123456789012:${name}")
      ]
    ]))
    error_message = "CI's rights must name the cluster and instance claims-handling creates."
  }
}

run "the_plan_role_gets_read_policies_only" {
  command = plan

  assert {
    condition = toset([
      for a in values(aws_iam_role_policy_attachment.ci_stack) : a.role
    ]) == toset(["aip-c01-capstone-dev-ci-plan", "aip-c01-capstone-dev-ci-apply"])
    error_message = "Only the plan and apply roles get these policies, never the test-runner."
  }

  assert {
    condition = alltrue(flatten([
      for key, a in aws_iam_role_policy_attachment.ci_stack : [
        for s in data.aws_iam_policy_document.ci_stack[split("/", key)[1]].statement : [
          for action in s.actions :
          can(regex("^[a-z0-9-]+:(Get|List|Describe)", action))
          || contains(["apigateway:GET", "states:ValidateStateMachineDefinition"], action)
        ]
      ] if a.role == "aip-c01-capstone-dev-ci-plan"
    ]))
    error_message = "A pull request's plan must not be able to change anything."
  }
}

run "ci_cannot_delete_what_must_survive" {
  command = plan

  assert {
    condition = length(setintersection(
      toset([
        "cognito-idp:DeleteUserPool",
        "rds:DeleteDBCluster",
        "s3:DeleteBucket",
        "s3:DeleteObjectVersion",
        "glue:DeleteDatabase",
        "glue:DeleteTable",
        "athena:DeleteWorkGroup",
        # Deletes every finding and setting.
        "macie2:DisableMacie",
      ]),
      toset(flatten([for doc in values(data.aws_iam_policy_document.ci_stack) : [for s in doc.statement : s.actions]])),
    )) == 0
    error_message = "The users, the Claims, the documents and the lake must survive a bad apply."
  }
}

run "ci_starts_the_migrator_and_the_ingestion_and_no_other_function" {
  command = plan

  assert {
    condition = toset(flatten([
      for doc in concat([data.aws_iam_policy_document.ci_plan, data.aws_iam_policy_document.ci_apply], values(data.aws_iam_policy_document.ci_stack)) : [
        for s in doc.statement : s.resources if contains(s.actions, "lambda:InvokeFunction")
      ]
      ])) == toset([
      "arn:aws:lambda:us-east-1:123456789012:function:aip-c01-capstone-dev-claims-handling-migrator",
      "arn:aws:lambda:us-east-1:123456789012:function:aip-c01-capstone-dev-claims-handling-migrator:*",
      "arn:aws:lambda:us-east-1:123456789012:function:aip-c01-capstone-dev-claims-handling-index-policy",
      "arn:aws:lambda:us-east-1:123456789012:function:aip-c01-capstone-dev-claims-handling-index-policy:*",
    ])
    error_message = "Apply must be able to run the migrator and the Policy's ingestion, and only those."
  }
}

run "ci_rights_are_narrow_where_the_service_allows_it" {
  command = plan

  assert {
    condition = alltrue(flatten([
      for doc in values(data.aws_iam_policy_document.ci_stack) : [
        for s in doc.statement : [for a in s.actions : !strcontains(a, "*")]
      ]
    ]))
    error_message = "CI policies must not use * in actions (#32)."
  }

  # The Service Authorization Reference lists no resource type for these.
  assert {
    condition = length(setsubtract(
      toset(flatten([
        for doc in values(data.aws_iam_policy_document.ci_stack) : [
          for s in doc.statement : s.actions if contains(s.resources, "*")
        ]
      ])),
      toset([
        "application-signals:StartDiscovery",
        "bedrock:CreateBlueprint",
        "bedrock:CreateKnowledgeBase",
        "bedrock-agentcore:CreateGateway",
        "bedrock-agentcore:CreatePolicyEngine",
        "cloudfront:CreateDistribution",
        "cloudfront:CreateFunction",
        "cloudfront:CreateOriginAccessControl",
        "cloudfront:CreateOriginRequestPolicy",
        "cloudfront:CreateResponseHeadersPolicy",
        "cloudfront:ListCachePolicies",
        "cognito-idp:CreateUserPool",
        "cognito-idp:DescribeUserPoolDomain",
        "logs:DescribeResourcePolicies",
        "logs:PutResourcePolicy",
        "macie2:DescribeBuckets",
        "macie2:EnableMacie",
        "macie2:GetAutomatedDiscoveryConfiguration",
        "macie2:GetClassificationScope",
        "macie2:GetMacieSession",
        "macie2:GetSensitivityInspectionTemplate",
        "macie2:UpdateAutomatedDiscoveryConfiguration",
        "macie2:UpdateClassificationScope",
        "macie2:UpdateSensitivityInspectionTemplate",
        "s3:ListAllMyBuckets",
        "ssm:DescribeParameters",
        "states:ValidateStateMachineDefinition",
        "xray:GetIndexingRules",
        "xray:GetTraceSegmentDestination",
        "xray:UpdateIndexingRule",
        "xray:UpdateTraceSegmentDestination",
      ]),
    )) == 0
    error_message = "A `*` resource is only for actions that support nothing narrower."
  }

  assert {
    condition = alltrue(flatten([
      for doc in values(data.aws_iam_policy_document.ci_stack) : [
        for s in doc.statement : anytrue([
          for c in s.condition :
          c.variable == "iam:PassedToService" && (
            toset(c.values) == toset(["apigateway.amazonaws.com", "events.amazonaws.com", "states.amazonaws.com"])
            # Bedrock gets one role, by name (the same name is in claims-handling's tests).
            || c.values == tolist(["bedrock.amazonaws.com"]) && s.resources == toset(["arn:aws:iam::123456789012:role/aip-c01-capstone-dev-claims-handling-knowledge-base"])
            # And so does AgentCore.
            || c.values == tolist(["bedrock-agentcore.amazonaws.com"]) && s.resources == toset(["arn:aws:iam::123456789012:role/aip-c01-capstone-dev-claims-handling-agent-gateway"])
          )
        ]) if contains(s.actions, "iam:PassRole")
      ]
    ]))
    error_message = "Every iam:PassRole must name the services the stacks hand a role to (#32)."
  }

  # AdministratorAccess on one project role would undo everything above.
  assert {
    condition = alltrue(flatten([
      for doc in values(data.aws_iam_policy_document.ci_stack) : [
        for s in doc.statement : anytrue([
          for c in s.condition :
          c.variable == "iam:PolicyARN" && toset(c.values) == toset([
            "arn:aws:iam::123456789012:policy/aip-c01-capstone-dev-ci-*",
          ])
        ]) if contains(s.actions, "iam:AttachRolePolicy")
      ]
    ]))
    error_message = "CI may attach its own policies only, and none of AWS's (#32)."
  }
}

# The Policy's search index (#172). An agent or a model answers from what it may read, so
# starting one is a way to that data.
run "ci_calls_no_model_and_reads_no_secret" {
  command = plan

  assert {
    condition = length(setintersection(
      toset([
        "bedrock:ApplyGuardrail",
        "bedrock:Converse",
        "bedrock:InvokeAgent",
        "bedrock:InvokeInlineAgent",
        "bedrock:InvokeModel",
        "bedrock:InvokeModelWithResponseStream",
        "bedrock:Rerank",
        "bedrock:Retrieve",
        "bedrock:RetrieveAndGenerate",
        "bedrock:StartIngestionJob",
        "bedrock:IngestKnowledgeBaseDocuments",
        "bedrock-agentcore:InvokeAgentRuntime",
        "secretsmanager:BatchGetSecretValue",
        "secretsmanager:GetSecretValue",
        # With these CI could choose the password, or open the secret to someone else.
        "secretsmanager:PutResourcePolicy",
        "secretsmanager:PutSecretValue",
        "secretsmanager:UpdateSecret",
      ]),
      toset(flatten([
        for doc in concat(
          [data.aws_iam_policy_document.ci_plan, data.aws_iam_policy_document.ci_apply],
          values(data.aws_iam_policy_document.ci_stack),
        ) : [for s in doc.statement : s.actions]
      ])),
    )) == 0
    error_message = "Neither deploy role may call a model, ask the Knowledge Base or touch a secret's value."
  }

  # AWS checks a new Cedar policy by calling the Gateway as whoever makes it, so apply
  # needs this right. It opens no tool: Cedar has no policy for the apply role.
  assert {
    condition = flatten([
      for name, doc in data.aws_iam_policy_document.ci_stack : [
        for s in doc.statement : { policy = name, sid = s.sid } if contains(s.actions, "bedrock-agentcore:InvokeGateway")
      ]
    ]) == [{ policy = "manage-agent", sid = "CedarPoliciesCheck" }]
    error_message = "Only apply may call the agent's Gateway, and only to have a policy checked."
  }

  # ManageAdminPolicy would allow a Cedar policy for every Gateway at once.
  assert {
    condition = !contains(flatten([
      for doc in values(data.aws_iam_policy_document.ci_stack) : [for s in doc.statement : s.actions]
    ]), "bedrock-agentcore:ManageAdminPolicy")
    error_message = "Apply may write Cedar policies for a named Gateway only."
  }
}

run "ci_can_build_the_agents_parts_and_nothing_wider" {
  command = plan

  assert {
    condition = { for s in data.aws_iam_policy_document.ci_stack["read-agent"].statement : s.sid => s.resources } == {
      AgentBucketRead       = toset(["arn:aws:s3:::aip-c01-capstone-dev-claims-handling-agent-123456789012"])
      KnowledgeBasesRead    = toset(["arn:aws:bedrock:us-east-1:123456789012:knowledge-base/*"])
      PolicyIndexSecretRead = toset(["arn:aws:secretsmanager:us-east-1:123456789012:secret:aip-c01-capstone-dev-claims-handling-policy-index-*"])
      AgentGatewayRead      = toset(["arn:aws:bedrock-agentcore:us-east-1:123456789012:gateway/aip-c01-capstone-dev-claims-handling-agent-*", "arn:aws:bedrock-agentcore:us-east-1:123456789012:policy-engine/aip_c01_capstone_dev_claims_handling_agent-*"])
    }
    error_message = "A plan may read the settings of the agent bucket, the Knowledge Base, the secret and the agent's Gateway."
  }

  assert {
    condition = { for s in data.aws_iam_policy_document.ci_stack["manage-agent"].statement : s.sid => s.resources } == {
      AgentBucketManage       = toset(["arn:aws:s3:::aip-c01-capstone-dev-claims-handling-agent-123456789012"])
      KnowledgeBaseCreate     = toset(["*"])
      KnowledgeBasesManage    = toset(["arn:aws:bedrock:us-east-1:123456789012:knowledge-base/*"])
      PolicyIndexSecretManage = toset(["arn:aws:secretsmanager:us-east-1:123456789012:secret:aip-c01-capstone-dev-claims-handling-policy-index-*"])
      PolicyIngestionInvoke = toset([
        "arn:aws:lambda:us-east-1:123456789012:function:aip-c01-capstone-dev-claims-handling-index-policy",
        "arn:aws:lambda:us-east-1:123456789012:function:aip-c01-capstone-dev-claims-handling-index-policy:*",
      ])
      PassKnowledgeBaseRole = toset(["arn:aws:iam::123456789012:role/aip-c01-capstone-dev-claims-handling-knowledge-base"])
      AgentGatewayCreate    = toset(["*"])
      # Not a wildcard: IAM reads $${*} as the character *.
      AgentGatewayTagNew = toset([
        "arn:aws:bedrock-agentcore:us-east-1:123456789012:gateway/$${*}",
        "arn:aws:bedrock-agentcore:us-east-1:123456789012:policy-engine/$${*}",
        "arn:aws:bedrock-agentcore:us-east-1:123456789012:workload-identity-directory/default",
        "arn:aws:bedrock-agentcore:us-east-1:123456789012:workload-identity-directory/default/workload-identity/aip-c01-capstone-dev-claims-handling-agent-*",
      ])
      AgentGatewayIdentityCreate = toset([
        "arn:aws:bedrock-agentcore:us-east-1:123456789012:workload-identity-directory/default",
        "arn:aws:bedrock-agentcore:us-east-1:123456789012:workload-identity-directory/default/workload-identity/aip-c01-capstone-dev-claims-handling-agent-*",
      ])
      AgentGatewayManage   = toset(["arn:aws:bedrock-agentcore:us-east-1:123456789012:gateway/aip-c01-capstone-dev-claims-handling-agent-*"])
      CedarPoliciesManage  = toset(["arn:aws:bedrock-agentcore:us-east-1:123456789012:policy-engine/aip_c01_capstone_dev_claims_handling_agent-*"])
      CedarPoliciesCheck   = toset(["arn:aws:bedrock-agentcore:us-east-1:123456789012:gateway/aip-c01-capstone-dev-claims-handling-agent-*"])
      PassAgentGatewayRole = toset(["arn:aws:iam::123456789012:role/aip-c01-capstone-dev-claims-handling-agent-gateway"])
    }
    error_message = "Apply may manage what this slice deploys, by name wherever the service allows it."
  }

  assert {
    condition = one([
      for s in data.aws_iam_policy_document.ci_stack["manage-agent"].statement : (
        toset(s.actions) == toset(["bedrock-agentcore:TagResource"])
        && one(s.condition).test == "StringEquals"
        && one(s.condition).variable == "aws:RequestTag/Project"
        && toset(one(s.condition).values) == toset(["aip-c01-capstone"])
      ) if s.sid == "AgentGatewayTagNew"
    ])
    error_message = "What is being made may only be tagged, and only as this project's."
  }

  # AWS lists it as needed to give a Gateway a target.
  assert {
    condition = [
      for s in data.aws_iam_policy_document.ci_stack["manage-agent"].statement : s.sid
      if contains(s.actions, "bedrock-agentcore:SynchronizeGatewayTargets")
    ] == ["AgentGatewayManage"]
    error_message = "Apply may synchronize the targets of the agent's Gateway only."
  }

  # Every call that the AWS provider (6.75.0) makes for a Gateway, a target, a policy
  # engine or a policy, on the two kinds of ARN. Creating the first and third is above.
  # A delete of a Gateway lists its targets first. The source is internal/service/bedrockagentcore.
  assert {
    condition = {
      for kind in ["gateway", "policy-engine"] : kind => toset(flatten([
        for name in ["read-agent", "manage-agent"] : [
          for s in data.aws_iam_policy_document.ci_stack[name].statement : s.actions
          if contains(["AgentGatewayRead", kind == "gateway" ? "AgentGatewayManage" : "CedarPoliciesManage"], s.sid)
        ]
      ]))
      } == {
      for kind, writes in {
        gateway = [
          "CreateGatewayTarget", "DeleteGateway", "DeleteGatewayTarget", "ListGatewayTargets",
          "SynchronizeGatewayTargets", "TagResource", "UntagResource", "UpdateGateway", "UpdateGatewayTarget",
        ]
        policy-engine = [
          "CreatePolicy", "DeletePolicy", "DeletePolicyEngine", "TagResource", "UntagResource",
          "UpdatePolicy", "UpdatePolicyEngine",
        ]
      } :
      kind => toset([
        for action in concat(writes, ["GetGateway", "GetGatewayTarget", "GetPolicy", "GetPolicyEngine", "ListTagsForResource"]) :
        "bedrock-agentcore:${action}"
      ])
    }
    error_message = "Apply needs each call that the provider makes for the agent's Gateway and its policy engine, and no more."
  }
}

# Cloud tests sign in as the test users with their passwords.
run "the_test_runner_can_sign_in_to_this_projects_pool" {
  command = plan

  assert {
    condition = anytrue([
      for s in data.aws_iam_policy_document.ci_test_runner.statement :
      s.actions == toset(["cognito-idp:AdminInitiateAuth"])
      && s.resources == toset(["arn:aws:cognito-idp:us-east-1:123456789012:userpool/*"])
      && toset([for c in s.condition : "${c.variable}=${join(",", c.values)}"]) == toset([
        "aws:ResourceTag/Project=aip-c01-capstone", "aws:ResourceTag/Environment=dev",
      ])
    ])
    error_message = "The test-runner must be able to sign a test user in, in this environment's pool only."
  }
}

run "ci_can_give_a_function_the_tracing_layer_and_manage_alarms" {
  command = plan

  assert {
    condition = {
      for sid, s in { for s in data.aws_iam_policy_document.ci_stack["manage-observability"].statement : s.sid => s } : sid => s.resources
      } == {
      AlarmsManage     = toset(["arn:aws:cloudwatch:us-east-1:123456789012:alarm:aip-c01-capstone-dev-*"])
      DashboardsManage = toset(["arn:aws:cloudwatch::123456789012:dashboard/aip-c01-capstone-dev-*"])
      TracingLayerUse  = toset(["arn:aws:lambda:us-east-1:615299751070:layer:AWSOpenTelemetryDistroPython:*"])
    }
    error_message = "Apply needs the project's alarms and dashboards, and AWS's layer."
  }
}

# Live updates (#119).
run "ci_can_manage_the_websocket_and_what_becomes_of_a_failed_event" {
  command = plan

  assert {
    condition = alltrue([
      for action in ["apigateway:GET", "apigateway:POST", "apigateway:PATCH", "apigateway:PUT", "apigateway:DELETE"] : length(setsubtract(
        ["arn:aws:apigateway:us-east-1::/apis", "arn:aws:apigateway:us-east-1::/apis/*"],
        toset(flatten([
          for doc in values(data.aws_iam_policy_document.ci_stack) : [for s in doc.statement : s.resources if contains(s.actions, action)]
        ])),
      )) == 0
    ])
    error_message = "A WebSocket API is under /apis, not under /restapis."
  }

  assert {
    condition = alltrue([
      for action in ["Get", "Put", "Update", "Delete"] : toset(flatten([
        for doc in values(data.aws_iam_policy_document.ci_stack) : [
          for s in doc.statement : s.resources if contains(s.actions, "lambda:${action}FunctionEventInvokeConfig")
        ]
      ])) == toset(["arn:aws:lambda:us-east-1:123456789012:function:aip-c01-capstone-dev-*"])
    ])
    error_message = "CI must manage where a failed event of this project's functions goes, and of no others."
  }
}

# Macie (#120). cost-guard pauses it at the budget cap; a deploy must leave it paused.
run "ci_can_set_macie_up_but_never_undo_a_pause" {
  command = plan

  assert {
    condition = !contains(flatten([
      for doc in concat(
        [data.aws_iam_policy_document.ci_plan, data.aws_iam_policy_document.ci_apply],
        values(data.aws_iam_policy_document.ci_stack),
      ) : [for s in doc.statement : s.actions]
    ]), "macie2:UpdateMacieSession")
    error_message = "Only cost-guard may pause Macie or turn it back on."
  }

  assert {
    condition = alltrue([
      for action in ["Create", "Delete", "Get"] : toset(flatten([
        for doc in values(data.aws_iam_policy_document.ci_stack) : [
          for s in doc.statement : s.resources if contains(s.actions, "macie2:${action}CustomDataIdentifier")
        ]
      ])) == toset(["arn:aws:macie2:us-east-1:123456789012:custom-data-identifier/*"])
    ])
    error_message = "CI must manage the identifier for our policy numbers, and no other kind of Macie resource."
  }

  # Macie refuses to leave out a bucket it doesn't know, so configuring asks it first.
  assert {
    condition = alltrue(flatten([
      for doc in values(data.aws_iam_policy_document.ci_stack) : [
        for s in doc.statement : contains(s.actions, "macie2:DescribeBuckets")
        if contains(s.actions, "macie2:UpdateClassificationScope")
      ]
    ]))
    error_message = "Apply must be able to read which buckets Macie knows."
  }

  # The provider looks the login page's style up by listing the pool's clients.
  assert {
    condition = alltrue(flatten([
      for doc in values(data.aws_iam_policy_document.ci_stack) : [
        for s in doc.statement : contains(s.actions, "cognito-idp:ListUserPoolClients")
        if contains(s.actions, "cognito-idp:DescribeManagedLoginBrandingByClient")
      ]
    ]))
    error_message = "A plan must be able to refresh the login page's style."
  }

  # Turning Macie on for the first time creates its service-linked role.
  assert {
    condition = anytrue(flatten([
      for doc in values(data.aws_iam_policy_document.ci_stack) : [
        for s in doc.statement :
        s.resources == toset(["arn:aws:iam::123456789012:role/aws-service-role/macie.amazonaws.com/AWSServiceRoleForAmazonMacie"])
        && one(s.condition).variable == "iam:AWSServiceName"
        && one(s.condition).values == tolist(["macie.amazonaws.com"])
        if contains(s.actions, "iam:CreateServiceLinkedRole")
      ]
    ]))
    error_message = "Apply must be able to create Macie's own role, and only that one for Macie."
  }
}

# Transaction Search (#170).
run "ci_can_turn_transaction_search_on_and_read_no_trace" {
  command = plan

  # AWS documents these for whoever turns it on ("Enable transaction search").
  assert {
    condition = length(setsubtract(
      [
        "application-signals:StartDiscovery",
        "logs:PutResourcePolicy",
        "xray:UpdateIndexingRule",
        "xray:UpdateTraceSegmentDestination",
      ],
      toset(flatten([for s in data.aws_iam_policy_document.ci_stack["manage-foundation"].statement : s.actions])),
    )) == 0
    error_message = "Apply must be able to turn Transaction Search on."
  }

  # X-Ray makes the log groups with the rights of whoever turns it on.
  assert {
    condition = alltrue([
      for action in ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutRetentionPolicy"] : toset(flatten([
        for s in data.aws_iam_policy_document.ci_stack["manage-foundation"].statement : s.resources if contains(s.actions, action)
        ])) == toset([
        "arn:aws:logs:us-east-1:123456789012:log-group:aws/spans:*",
        "arn:aws:logs:us-east-1:123456789012:log-group:/aws/application-signals/data:*",
      ])
    ])
    error_message = "Foundation's rights on log groups must cover the two of Transaction Search, and no others."
  }

  assert {
    condition = anytrue(flatten([
      for doc in values(data.aws_iam_policy_document.ci_stack) : [
        for s in doc.statement :
        s.resources == toset(["arn:aws:iam::123456789012:role/aws-service-role/application-signals.cloudwatch.amazonaws.com/AWSServiceRoleForCloudWatchApplicationSignals"])
        && one(s.condition).variable == "iam:AWSServiceName"
        && one(s.condition).values == tolist(["application-signals.cloudwatch.amazonaws.com"])
        if contains(s.actions, "iam:CreateServiceLinkedRole")
      ]
    ]))
    error_message = "Apply must be able to create the service's own role, and only that one for it."
  }

  # No condition on either: iam:AWSServiceName isn't sent with iam:GetRole.
  assert {
    condition = alltrue([
      for action, resource in {
        "cloudtrail:CreateServiceLinkedChannel" = "arn:aws:cloudtrail:us-east-1:123456789012:channel/aws-service-channel/application-signals/*"
        "iam:GetRole"                           = "arn:aws:iam::123456789012:role/aws-service-role/application-signals.cloudwatch.amazonaws.com/AWSServiceRoleForCloudWatchApplicationSignals"
        } : [
        for s in data.aws_iam_policy_document.ci_stack["manage-foundation"].statement : [tolist(s.resources), length(s.condition)] if contains(s.actions, action)
      ] == [[tolist([resource]), 0]]
    ])
    error_message = "Apply must be able to open Application Signals' own CloudTrail channel and read its own role, and no others."
  }

  assert {
    condition = length(setintersection(
      toset([
        "logs:DeleteLogGroup",
        "logs:DeleteResourcePolicy",
        "logs:FilterLogEvents",
        "logs:GetLogEvents",
        "logs:StartQuery",
        "xray:BatchGetTraces",
        "xray:GetTraceSummaries",
      ]),
      toset(flatten([
        for name in ["read-platform", "manage-foundation"] : [for s in data.aws_iam_policy_document.ci_stack[name].statement : s.actions]
      ])),
    )) == 0
    error_message = "A deploy must not read a trace, nor delete what stores them or lets X-Ray write them."
  }
}
