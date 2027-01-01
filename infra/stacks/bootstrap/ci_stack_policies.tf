# What the plan and apply roles may do with the stacks after bootstrap (#111). Same
# rules as ci_policies.tf; a policy per stack, because a role's inline policies
# together may have only 10,240 characters. A new resource kind goes here twice:
# read in ci-read-<stack>, change in ci-manage-<stack>.
#
# None of them reads or writes business data: no rds-data, no secret values, no object of
# the intake bucket or the lake, and no call to a model or an agent. `bootstrap` `tofu test` holds that.
# None can delete what `prevent_destroy` keeps either.

locals {
  ci_policy_arn_prefix = "arn:aws:iam::${var.aws_account_id}:policy/${local.name_prefix}-ci-"

  parameter_arn_prefix = "arn:aws:ssm:${local.account_arn_part}:parameter/${var.project}/${var.environment}"
  # Not all of the environment's: evals/ and personas/ hold passwords.
  contract_parameter_arns = [for stack in ["bootstrap", "foundation", "claims-handling", "dev-tools", "web"] : "${local.parameter_arn_prefix}/${stack}/*"]

  user_pool_arns = ["arn:aws:cognito-idp:${local.account_arn_part}:userpool/*"]
  # Each stack picks its own prefix in its locals.tf; this one adds its name.
  claims_handling_prefix = "${local.name_prefix}-claims-handling"
  # The provider makes up what follows the prefix, because the site's CSP shows the name
  # and it mustn't hold the account id. S3 allows a prefix of 37 characters, too few for
  # claims_handling_prefix and `intake`. The pattern also matches the bucket's objects, so no
  # object action may go with it (`bootstrap` `tofu test`).
  intake_bucket = "arn:aws:s3:::${local.name_prefix}-claims-intake-*"
  lake_buckets  = [for kind in ["lake", "athena"] : "arn:aws:s3:::${local.name_prefix}-portfolio-${kind}-${var.aws_account_id}"]
  site_bucket   = "arn:aws:s3:::${local.name_prefix}-web-site-${var.aws_account_id}"
  # REST APIs, and WebSocket APIs (`apis`).
  api_arns        = [for path in ["restapis", "restapis/*", "apis", "apis/*", "tags/*"] : "arn:aws:apigateway:${var.region}::/${path}"]
  api_account_arn = "arn:aws:apigateway:${var.region}::/account"

  rds_arn_prefix = "arn:aws:rds:${local.account_arn_part}"
  claims_database_arns = [
    "${local.rds_arn_prefix}:cluster:${local.claims_handling_prefix}",
    "${local.rds_arn_prefix}:db:${local.claims_handling_prefix}-*",
  ]
  state_machine_arns  = ["arn:aws:states:${local.account_arn_part}:stateMachine:${local.name_prefix}-*"]
  event_rule_arns     = ["arn:aws:events:${local.account_arn_part}:rule/${local.name_prefix}-*"]
  queue_arns          = ["arn:aws:sqs:${local.account_arn_part}:${local.name_prefix}-*"]
  table_arns          = ["arn:aws:dynamodb:${local.account_arn_part}:table/${local.name_prefix}-*"]
  bda_arns            = [for kind in ["data-automation-project", "blueprint"] : "arn:aws:bedrock:${local.account_arn_part}:${kind}/*"]
  service_log_groups  = [for group in ["apigateway", "vendedlogs/states"] : "arn:aws:logs:${local.account_arn_part}:log-group:/aws/${group}/${local.name_prefix}-*"]
  alarm_arns          = ["arn:aws:cloudwatch:${local.account_arn_part}:alarm:${local.name_prefix}-*"]
  dashboard_arns      = ["arn:aws:cloudwatch::${var.aws_account_id}:dashboard/${local.name_prefix}-*"]
  workgroup_arns      = ["arn:aws:athena:${local.account_arn_part}:workgroup/portfolio"]
  glue_arns           = [for path in ["catalog", "database/portfolio", "database/portfolio_raw"] : "arn:aws:glue:${local.account_arn_part}:${path}"]
  cloudfront_prefix   = "arn:aws:cloudfront::${var.aws_account_id}"
  distribution_arns   = ["${local.cloudfront_prefix}:distribution/*"]
  edge_function_arns  = ["${local.cloudfront_prefix}:function/${local.name_prefix}-*"]
  edge_settings_kinds = ["origin-access-control", "origin-request-policy", "response-headers-policy"]
  edge_settings_arns  = [for kind in local.edge_settings_kinds : "${local.cloudfront_prefix}:${kind}/*"]

  # Transaction Search (foundation's traces.tf). AWS picks the names of its log groups.
  spans_log_group          = "arn:aws:logs:${local.account_arn_part}:log-group:aws/spans"
  application_signals_role = "arn:aws:iam::${var.aws_account_id}:role/aws-service-role/application-signals.cloudwatch.amazonaws.com/AWSServiceRoleForCloudWatchApplicationSignals"
  trace_log_groups         = [for group in ["aws/spans", "/aws/application-signals/data"] : "arn:aws:logs:${local.account_arn_part}:log-group:${group}:*"]

  agent_bucket = "arn:aws:s3:::${local.claims_handling_prefix}-agent-${var.aws_account_id}"
  # A Knowledge Base's id is random, so its name can't narrow this. Its data sources and
  # ingestion jobs have no ARN of their own.
  knowledge_base_arns = ["arn:aws:bedrock:${local.account_arn_part}:knowledge-base/*"]
  # Secrets Manager adds six characters to a secret's name.
  policy_index_secret_arn = "arn:aws:secretsmanager:${local.account_arn_part}:secret:${local.claims_handling_prefix}-policy-index-*"

  # Their ids are the name and ten more characters. A policy engine's name has no hyphens;
  # its policies are under its own ARN.
  agent_gateway_arns = ["arn:aws:bedrock-agentcore:${local.account_arn_part}:gateway/${local.claims_handling_prefix}-agent-*"]
  policy_engine_arns = ["arn:aws:bedrock-agentcore:${local.account_arn_part}:policy-engine/${replace(local.claims_handling_prefix, "-", "_")}_agent-*"]

  macie_identifier_arns = ["arn:aws:macie2:${local.account_arn_part}:custom-data-identifier/*"]

  # `tofu plan` reads every setting the provider knows, set or not.
  bucket_settings_read = [
    "s3:GetAccelerateConfiguration",
    "s3:GetBucketAbac",
    "s3:GetBucketAcl",
    "s3:GetBucketCORS",
    "s3:GetBucketLocation",
    "s3:GetBucketLogging",
    "s3:GetBucketNotification",
    "s3:GetBucketObjectLockConfiguration",
    "s3:GetBucketOwnershipControls",
    "s3:GetBucketPolicy",
    "s3:GetBucketPublicAccessBlock",
    "s3:GetBucketRequestPayment",
    "s3:GetBucketTagging",
    "s3:GetBucketVersioning",
    "s3:GetBucketWebsite",
    "s3:GetEncryptionConfiguration",
    "s3:GetLifecycleConfiguration",
    "s3:GetReplicationConfiguration",
    "s3:ListBucket",
    "s3:ListTagsForResource",
  ]
  # No s3:DeleteBucket: replacing a bucket is the owner's decision.
  bucket_settings_manage = [
    "s3:CreateBucket",
    "s3:DeleteBucketPolicy",
    "s3:PutBucketCORS",
    "s3:PutBucketNotification",
    "s3:PutBucketOwnershipControls",
    "s3:PutBucketPolicy",
    "s3:PutBucketPublicAccessBlock",
    "s3:PutBucketTagging",
    "s3:PutBucketVersioning",
    "s3:PutEncryptionConfiguration",
    "s3:PutLifecycleConfiguration",
    "s3:TagResource",
    "s3:UntagResource",
  ]

  # Every statement is { actions, resources, conditions = [{ test, variable, values }] }.
  ci_read_policies = {
    read-platform = {
      ContractsRead = {
        resources = local.contract_parameter_arns
        actions   = ["ssm:GetParameter", "ssm:GetParameters", "ssm:ListTagsForResource"]
      }
      ParametersList = {
        # ssm:DescribeParameters supports no resource-level permissions.
        resources = ["*"]
        actions   = ["ssm:DescribeParameters"]
      }
      UserPoolsRead = {
        resources = local.user_pool_arns
        actions = [
          "cognito-idp:DescribeManagedLoginBranding",
          "cognito-idp:DescribeManagedLoginBrandingByClient",
          "cognito-idp:DescribeUserPool",
          "cognito-idp:DescribeUserPoolClient",
          "cognito-idp:GetGroup",
          "cognito-idp:GetUserPoolMfaConfig",
          "cognito-idp:ListTagsForResource",
          "cognito-idp:ListUserPoolClients",
        ]
      }
      UserPoolDomainsRead = {
        # cognito-idp:DescribeUserPoolDomain supports no resource-level permissions.
        resources = ["*"]
        actions   = ["cognito-idp:DescribeUserPoolDomain"]
      }
      ApiGatewayRead = {
        # An API's id is random, so its name can't narrow this.
        resources = concat([local.api_account_arn], local.api_arns)
        actions   = ["apigateway:GET"]
      }
      CiPoliciesRead = {
        resources = ["${local.ci_policy_arn_prefix}*"]
        actions   = ["iam:GetPolicy", "iam:GetPolicyVersion", "iam:ListPolicyTags", "iam:ListPolicyVersions"]
      }
      FunctionSettingsRead = {
        resources = [local.project_function_arns]
        actions   = ["lambda:GetFunctionConcurrency", "lambda:GetFunctionConfiguration", "lambda:GetFunctionEventInvokeConfig"]
      }
      SiteBucketRead = {
        resources = [local.site_bucket]
        actions   = local.bucket_settings_read
      }
      SiteFilesRead = {
        resources = ["${local.site_bucket}/*"]
        actions   = ["s3:GetObject", "s3:GetObjectTagging"]
      }
      CdnRead = {
        resources = concat(local.distribution_arns, local.edge_function_arns, local.edge_settings_arns, ["${local.cloudfront_prefix}:cache-policy/*"])
        actions = [
          "cloudfront:DescribeFunction",
          "cloudfront:GetCachePolicy",
          "cloudfront:GetDistribution",
          "cloudfront:GetFunction",
          "cloudfront:GetOriginAccessControl",
          "cloudfront:GetOriginRequestPolicy",
          "cloudfront:GetResponseHeadersPolicy",
          "cloudfront:ListTagsForResource",
        ]
      }
      CachePoliciesList = {
        # cloudfront:ListCachePolicies supports no resource-level permissions.
        resources = ["*"]
        actions   = ["cloudfront:ListCachePolicies"]
      }
      MacieRead = {
        # macie2:GetMacieSession supports no resource-level permissions.
        resources = ["*"]
        actions   = ["macie2:GetMacieSession"]
      }
      TransactionSearchRead = {
        # None of these supports resource-level permissions.
        resources = ["*"]
        actions   = ["logs:DescribeResourcePolicies", "xray:GetIndexingRules", "xray:GetTraceSegmentDestination"]
      }
      SpansLogGroupRead = {
        resources = [local.spans_log_group]
        actions   = ["logs:ListTagsForResource"]
      }
    }

    read-contexts = {
      ContextBucketsRead = {
        resources = concat([local.intake_bucket], local.lake_buckets)
        actions   = local.bucket_settings_read
      }
      ClaimsDatabaseRead = {
        resources = concat(local.claims_database_arns, ["arn:aws:rds::${var.aws_account_id}:global-cluster:*"])
        actions = [
          "rds:DescribeDBClusters",
          "rds:DescribeDBInstances",
          "rds:DescribeGlobalClusters",
          "rds:ListTagsForResource",
        ]
      }
      TablesRead = {
        resources = local.table_arns
        actions = [
          "dynamodb:DescribeContinuousBackups",
          "dynamodb:DescribeTable",
          "dynamodb:DescribeTimeToLive",
          "dynamodb:ListTagsOfResource",
        ]
      }
      StateMachinesRead = {
        resources = local.state_machine_arns
        actions = [
          "states:DescribeStateMachine",
          "states:ListStateMachineVersions",
          "states:ListTagsForResource",
        ]
      }
      StateMachineCheck = {
        # Only analyses the text it is sent; supports no resource-level permissions.
        resources = ["*"]
        actions   = ["states:ValidateStateMachineDefinition"]
      }
      EventRulesRead = {
        resources = local.event_rule_arns
        actions   = ["events:DescribeRule", "events:ListTagsForResource", "events:ListTargetsByRule"]
      }
      QueuesRead = {
        resources = local.queue_arns
        actions   = ["sqs:GetQueueAttributes", "sqs:GetQueueUrl", "sqs:ListQueueTags"]
      }
      DataAutomationRead = {
        resources = local.bda_arns
        actions   = ["bedrock:GetBlueprint", "bedrock:GetDataAutomationProject", "bedrock:ListTagsForResource"]
      }
      ServiceLogGroupsRead = {
        resources = local.service_log_groups
        actions   = ["logs:ListTagsForResource"]
      }
      AlarmsRead = {
        resources = local.alarm_arns
        actions   = ["cloudwatch:DescribeAlarms", "cloudwatch:ListTagsForResource"]
      }
      DashboardsRead = {
        resources = local.dashboard_arns
        actions   = ["cloudwatch:GetDashboard", "cloudwatch:ListTagsForResource"]
      }
      WorkgroupRead = {
        resources = local.workgroup_arns
        actions   = ["athena:GetWorkGroup", "athena:ListTagsForResource"]
      }
      CatalogRead = {
        resources = local.glue_arns
        actions   = ["glue:GetDatabase", "glue:GetTags"]
      }
      MacieIdentifiersRead = {
        # An identifier's id is random, so its name can't narrow this.
        resources = local.macie_identifier_arns
        actions   = ["macie2:GetCustomDataIdentifier", "macie2:ListTagsForResource"]
      }
    }

    # What the settlement agent is made of; so far, the Policy's search index (#172) and
    # the Gateway to its tools (#176).
    read-agent = {
      AgentBucketRead = {
        resources = [local.agent_bucket]
        actions   = local.bucket_settings_read
      }
      KnowledgeBasesRead = {
        resources = local.knowledge_base_arns
        actions   = ["bedrock:GetDataSource", "bedrock:GetKnowledgeBase", "bedrock:ListTagsForResource"]
      }
      PolicyIndexSecretRead = {
        resources = [local.policy_index_secret_arn]
        actions   = ["secretsmanager:DescribeSecret", "secretsmanager:GetResourcePolicy"]
      }
      AgentGatewayRead = {
        resources = concat(local.agent_gateway_arns, local.policy_engine_arns)
        actions = [
          "bedrock-agentcore:GetGateway",
          "bedrock-agentcore:GetGatewayTarget",
          "bedrock-agentcore:GetPolicy",
          "bedrock-agentcore:GetPolicyEngine",
          "bedrock-agentcore:ListTagsForResource",
        ]
      }
    }
  }

  ci_manage_policies = {
    # CI keeps its own rights up to date from here on, but only policies named
    # <project>-<env>-ci-*; cost-guard's Deny isn't among them.
    manage-iam = {
      CiPoliciesManage = {
        resources = ["${local.ci_policy_arn_prefix}*"]
        actions = [
          "iam:CreatePolicy",
          "iam:CreatePolicyVersion",
          "iam:DeletePolicy",
          "iam:DeletePolicyVersion",
          "iam:TagPolicy",
          "iam:UntagPolicy",
        ]
      }
      AttachKnownPolicies = {
        resources = [local.project_role_arns]
        actions   = ["iam:AttachRolePolicy", "iam:DetachRolePolicy"]
        conditions = [{
          test     = "ArnLike"
          variable = "iam:PolicyARN"
          values   = ["${local.ci_policy_arn_prefix}*"]
        }]
      }
      PassProjectRolesToServices = {
        resources = [local.project_role_arns]
        actions   = ["iam:PassRole"]
        conditions = [{
          test     = "StringEquals"
          variable = "iam:PassedToService"
          values   = ["apigateway.amazonaws.com", "events.amazonaws.com", "states.amazonaws.com"]
        }]
      }
      # Only an account that never had a database needs it.
      DatabaseServiceRoleCreate = {
        resources = ["arn:aws:iam::${var.aws_account_id}:role/aws-service-role/rds.amazonaws.com/AWSServiceRoleForRDS"]
        actions   = ["iam:CreateServiceLinkedRole"]
        conditions = [{
          test     = "StringEquals"
          variable = "iam:AWSServiceName"
          values   = ["rds.amazonaws.com"]
        }]
      }
      # Turning Macie on creates it, once per account.
      MacieServiceRoleCreate = {
        resources = ["arn:aws:iam::${var.aws_account_id}:role/aws-service-role/macie.amazonaws.com/AWSServiceRoleForAmazonMacie"]
        actions   = ["iam:CreateServiceLinkedRole"]
        conditions = [{
          test     = "StringEquals"
          variable = "iam:AWSServiceName"
          values   = ["macie.amazonaws.com"]
        }]
      }
      # So does turning Transaction Search on, which calls StartDiscovery.
      ApplicationSignalsServiceRoleCreate = {
        resources = [local.application_signals_role]
        actions   = ["iam:CreateServiceLinkedRole"]
        conditions = [{
          test     = "StringEquals"
          variable = "iam:AWSServiceName"
          values   = ["application-signals.cloudwatch.amazonaws.com"]
        }]
      }
    }

    # No cognito-idp:DeleteUserPool: the users are in it.
    manage-foundation = {
      ContractsManage = {
        resources = local.contract_parameter_arns
        actions = [
          "ssm:AddTagsToResource",
          "ssm:DeleteParameter",
          "ssm:PutParameter",
          "ssm:RemoveTagsFromResource",
        ]
      }
      UserPoolCreate = {
        # cognito-idp:CreateUserPool supports no resource-level permissions.
        resources = ["*"]
        actions   = ["cognito-idp:CreateUserPool"]
      }
      UserPoolsManage = {
        resources = local.user_pool_arns
        actions = [
          "cognito-idp:AddCustomAttributes",
          "cognito-idp:CreateGroup",
          "cognito-idp:CreateManagedLoginBranding",
          "cognito-idp:CreateUserPoolClient",
          "cognito-idp:CreateUserPoolDomain",
          "cognito-idp:DeleteGroup",
          "cognito-idp:DeleteManagedLoginBranding",
          "cognito-idp:DeleteUserPoolClient",
          "cognito-idp:DeleteUserPoolDomain",
          "cognito-idp:SetUserPoolMfaConfig",
          "cognito-idp:TagResource",
          "cognito-idp:UntagResource",
          "cognito-idp:UpdateGroup",
          "cognito-idp:UpdateManagedLoginBranding",
          "cognito-idp:UpdateUserPool",
          "cognito-idp:UpdateUserPoolClient",
          "cognito-idp:UpdateUserPoolDomain",
        ]
      }
      ApiGatewayAccountManage = {
        resources = [local.api_account_arn]
        actions   = ["apigateway:PATCH"]
      }
      # No macie2:UpdateMacieSession, so that no deploy can undo cost-guard's pause, and
      # no macie2:DisableMacie, which deletes the findings.
      MacieEnable = {
        # macie2:EnableMacie supports no resource-level permissions.
        resources = ["*"]
        actions   = ["macie2:EnableMacie"]
      }
      # This and the next three, with ApplicationSignalsServiceRoleCreate, are the policy AWS
      # documents for turning Transaction Search on ("Enable transaction search"). No
      # logs:DeleteResourcePolicy: without that policy X-Ray can't write any trace.
      TransactionSearchEnable = {
        # None of these supports resource-level permissions, or not for a policy of the
        # whole account.
        resources = ["*"]
        actions = [
          "application-signals:StartDiscovery",
          "logs:PutResourcePolicy",
          "xray:UpdateIndexingRule",
          "xray:UpdateTraceSegmentDestination",
        ]
      }
      # Both for Application Signals, which StartDiscovery sets up.
      ApplicationSignalsChannelCreate = {
        resources = ["arn:aws:cloudtrail:${local.account_arn_part}:channel/aws-service-channel/application-signals/*"]
        actions   = ["cloudtrail:CreateServiceLinkedChannel"]
      }
      ApplicationSignalsServiceRoleRead = {
        resources = [local.application_signals_role]
        actions   = ["iam:GetRole"]
      }
      # X-Ray makes the groups with the rights of whoever turns it on.
      TraceLogGroupsCreate = {
        resources = local.trace_log_groups
        actions   = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutRetentionPolicy"]
      }
      SpansLogGroupTag = {
        resources = [local.spans_log_group]
        actions   = ["logs:TagResource", "logs:UntagResource"]
      }
    }

    # No rds:DeleteDBCluster and no s3:DeleteBucket: the Claims are in them.
    manage-claims-handling = {
      ClaimsDatabaseManage = {
        # Creating checks the account's default groups too.
        resources = concat(local.claims_database_arns, [for kind in ["cluster-pg", "og", "pg", "subgrp"] : "${local.rds_arn_prefix}:${kind}:default*"])
        actions = [
          "rds:AddTagsToResource",
          "rds:CreateDBCluster",
          "rds:CreateDBInstance",
          "rds:DisableHttpEndpoint",
          "rds:EnableHttpEndpoint",
          "rds:ModifyDBCluster",
          "rds:ModifyDBInstance",
          "rds:RemoveTagsFromResource",
        ]
      }
      # The instance holds no data, so replacing it is allowed.
      ClaimsDatabaseInstanceDelete = {
        resources = ["${local.rds_arn_prefix}:db:${local.claims_handling_prefix}-*"]
        actions   = ["rds:DeleteDBInstance"]
      }
      # RDS makes the master password with the rights of whoever creates the
      # cluster. Nothing here can read it.
      DatabasePasswordCreate = {
        resources = ["arn:aws:secretsmanager:${local.account_arn_part}:secret:rds!cluster-*"]
        actions   = ["secretsmanager:CreateSecret", "secretsmanager:TagResource"]
      }
      DatabaseKeysDescribe = {
        # The ids of AWS's own keys differ per account; their aliases don't.
        resources = ["arn:aws:kms:${local.account_arn_part}:key/*"]
        actions   = ["kms:DescribeKey"]
        conditions = [{
          test     = "ForAnyValue:StringEquals"
          variable = "kms:ResourceAliases"
          values   = ["alias/aws/rds", "alias/aws/secretsmanager"]
        }]
      }
      # The migrator runs during apply, before the code that needs its schema.
      MigratorInvoke = {
        resources = [for suffix in ["", ":*"] : "arn:aws:lambda:${local.account_arn_part}:function:${local.claims_handling_prefix}-migrator${suffix}"]
        actions   = ["lambda:InvokeFunction"]
      }
      IntakeBucketManage = {
        resources = [local.intake_bucket]
        actions   = local.bucket_settings_manage
      }
      TablesManage = {
        resources = local.table_arns
        actions = [
          "dynamodb:CreateTable",
          "dynamodb:DeleteTable",
          "dynamodb:TagResource",
          "dynamodb:UntagResource",
          "dynamodb:UpdateContinuousBackups",
          "dynamodb:UpdateTable",
          "dynamodb:UpdateTimeToLive",
        ]
      }
      ApisManage = {
        # An API's id is random, so its name can't narrow this.
        resources = local.api_arns
        actions   = ["apigateway:DELETE", "apigateway:PATCH", "apigateway:POST", "apigateway:PUT"]
      }
      ServiceLogGroupsManage = {
        resources = local.service_log_groups
        actions = [
          "logs:CreateLogGroup",
          "logs:DeleteLogGroup",
          "logs:DeleteRetentionPolicy",
          "logs:PutRetentionPolicy",
          "logs:TagResource",
          "logs:UntagResource",
        ]
      }
    }

    manage-pipeline = {
      StateMachinesManage = {
        resources = local.state_machine_arns
        actions = [
          "states:CreateStateMachine",
          "states:DeleteStateMachine",
          "states:TagResource",
          "states:UntagResource",
          "states:UpdateStateMachine",
        ]
      }
      EventRulesManage = {
        resources = local.event_rule_arns
        actions = [
          "events:DeleteRule",
          "events:PutRule",
          "events:PutTargets",
          "events:RemoveTargets",
          "events:TagResource",
          "events:UntagResource",
        ]
      }
      QueuesManage = {
        resources = local.queue_arns
        actions = [
          "sqs:CreateQueue",
          "sqs:DeleteQueue",
          "sqs:SetQueueAttributes",
          "sqs:TagQueue",
          "sqs:UntagQueue",
        ]
      }
      # What becomes of an event that a function failed on.
      AsyncInvokesManage = {
        resources = [local.project_function_arns]
        actions = [
          "lambda:DeleteFunctionEventInvokeConfig",
          "lambda:PutFunctionEventInvokeConfig",
          "lambda:UpdateFunctionEventInvokeConfig",
        ]
      }
      BlueprintCreate = {
        # bedrock:CreateBlueprint supports no resource-level permissions.
        resources = ["*"]
        actions   = ["bedrock:CreateBlueprint"]
      }
      DataAutomationManage = {
        resources = local.bda_arns
        actions = [
          "bedrock:CreateDataAutomationProject",
          "bedrock:DeleteBlueprint",
          "bedrock:DeleteDataAutomationProject",
          "bedrock:TagResource",
          "bedrock:UntagResource",
          "bedrock:UpdateBlueprint",
          "bedrock:UpdateDataAutomationProject",
        ]
      }
      MacieIdentifiersManage = {
        resources = local.macie_identifier_arns
        actions = [
          "macie2:CreateCustomDataIdentifier",
          "macie2:DeleteCustomDataIdentifier",
          "macie2:TagResource",
          "macie2:UntagResource",
        ]
      }
      # What `//infra:macie:configure` needs after claims-handling is applied.
      MacieDiscoveryConfigure = {
        # None of these supports resource-level permissions.
        resources = ["*"]
        actions = [
          "macie2:DescribeBuckets",
          "macie2:GetAutomatedDiscoveryConfiguration",
          "macie2:GetClassificationScope",
          "macie2:GetSensitivityInspectionTemplate",
          "macie2:UpdateAutomatedDiscoveryConfiguration",
          "macie2:UpdateClassificationScope",
          "macie2:UpdateSensitivityInspectionTemplate",
          "s3:ListAllMyBuckets",
        ]
      }
    }

    # No bedrock:StartIngestionJob: the ingestion function does that. It works with the
    # Knowledge Base's role, so whoever may start one can have Bedrock read what that role can.
    manage-agent = {
      AgentBucketManage = {
        resources = [local.agent_bucket]
        actions   = local.bucket_settings_manage
      }
      KnowledgeBaseCreate = {
        # bedrock:CreateKnowledgeBase supports no resource-level permissions.
        resources = ["*"]
        actions   = ["bedrock:CreateKnowledgeBase"]
      }
      KnowledgeBasesManage = {
        resources = local.knowledge_base_arns
        actions = [
          "bedrock:CreateDataSource",
          "bedrock:DeleteDataSource",
          "bedrock:DeleteKnowledgeBase",
          "bedrock:TagResource",
          "bedrock:UntagResource",
          "bedrock:UpdateDataSource",
          "bedrock:UpdateKnowledgeBase",
        ]
      }
      # Not its value: the migrator writes that. No secretsmanager:UpdateSecret, which
      # could, so a new description needs the owner.
      PolicyIndexSecretManage = {
        resources = [local.policy_index_secret_arn]
        actions = [
          "secretsmanager:CreateSecret",
          "secretsmanager:DeleteSecret",
          "secretsmanager:TagResource",
          "secretsmanager:UntagResource",
        ]
      }
      # It runs during apply, when the passages changed.
      PolicyIngestionInvoke = {
        resources = [for suffix in ["", ":*"] : "arn:aws:lambda:${local.account_arn_part}:function:${local.claims_handling_prefix}-index-policy${suffix}"]
        actions   = ["lambda:InvokeFunction"]
      }
      PassKnowledgeBaseRole = {
        resources = ["arn:aws:iam::${var.aws_account_id}:role/${local.claims_handling_prefix}-knowledge-base"]
        actions   = ["iam:PassRole"]
        conditions = [{
          test     = "StringEquals"
          variable = "iam:PassedToService"
          values   = ["bedrock.amazonaws.com"]
        }]
      }
      AgentGatewayCreate = {
        # Creating supports no resource-level permissions for either.
        resources = ["*"]
        actions   = ["bedrock-agentcore:CreateGateway", "bedrock-agentcore:CreatePolicyEngine"]
      }
      # A create with tags is checked before there is an id, against an ARN that ends in the
      # character *. IAM reads $${*} as just that character, so this matches nothing that exists.
      # The Gateway gives its tags to its identity (below), which has its name from the start.
      # AWS checks that tagging on the identity's directory too.
      AgentGatewayTagNew = {
        resources = [
          for path in [
            "gateway/$${*}",
            "policy-engine/$${*}",
            "workload-identity-directory/default",
            "workload-identity-directory/default/workload-identity/${local.claims_handling_prefix}-agent-*",
          ] : "arn:aws:bedrock-agentcore:${local.account_arn_part}:${path}"
        ]
        actions = ["bedrock-agentcore:TagResource"]
        conditions = [{
          test     = "StringEquals"
          variable = "aws:RequestTag/Project"
          values   = [var.project]
        }]
      }
      # A new Gateway makes its own identity, named after its id, with the caller's rights.
      # AWS checks both resources.
      AgentGatewayIdentityCreate = {
        resources = [
          for suffix in ["", "/workload-identity/${local.claims_handling_prefix}-agent-*"] :
          "arn:aws:bedrock-agentcore:${local.account_arn_part}:workload-identity-directory/default${suffix}"
        ]
        actions = ["bedrock-agentcore:CreateWorkloadIdentity"]
      }
      AgentGatewayManage = {
        resources = local.agent_gateway_arns
        actions = [
          "bedrock-agentcore:CreateGatewayTarget",
          "bedrock-agentcore:DeleteGateway",
          "bedrock-agentcore:DeleteGatewayTarget",
          "bedrock-agentcore:ListGatewayTargets", # the provider lists the targets before it deletes a Gateway
          "bedrock-agentcore:SynchronizeGatewayTargets",
          "bedrock-agentcore:TagResource",
          "bedrock-agentcore:UntagResource",
          "bedrock-agentcore:UpdateGateway",
          "bedrock-agentcore:UpdateGatewayTarget",
        ]
      }
      CedarPoliciesManage = {
        resources = local.policy_engine_arns
        actions = [
          "bedrock-agentcore:CreatePolicy",
          "bedrock-agentcore:DeletePolicy",
          "bedrock-agentcore:DeletePolicyEngine",
          "bedrock-agentcore:TagResource",
          "bedrock-agentcore:UntagResource",
          "bedrock-agentcore:UpdatePolicy",
          "bedrock-agentcore:UpdatePolicyEngine",
        ]
      }
      # AWS checks a new Cedar policy against the Gateway by calling it as whoever makes the
      # policy. That opens no tool: Cedar has no policy for the apply role.
      CedarPoliciesCheck = {
        resources = local.agent_gateway_arns
        actions   = ["bedrock-agentcore:InvokeGateway", "bedrock-agentcore:ManageResourceScopedPolicy"]
      }
      PassAgentGatewayRole = {
        resources = ["arn:aws:iam::${var.aws_account_id}:role/${local.claims_handling_prefix}-agent-gateway"]
        actions   = ["iam:PassRole"]
        conditions = [{
          test     = "StringEquals"
          variable = "iam:PassedToService"
          values   = ["bedrock-agentcore.amazonaws.com"]
        }]
      }
    }

    manage-observability = {
      AlarmsManage = {
        resources = local.alarm_arns
        actions = [
          "cloudwatch:DeleteAlarms",
          "cloudwatch:PutMetricAlarm",
          "cloudwatch:TagResource",
          "cloudwatch:UntagResource",
        ]
      }
      DashboardsManage = {
        resources = local.dashboard_arns
        actions = [
          "cloudwatch:DeleteDashboards",
          "cloudwatch:PutDashboard",
          "cloudwatch:TagResource",
          "cloudwatch:UntagResource",
        ]
      }
      # Whoever gives a function a layer must be able to read it. The account is AWS's
      # (modules/python-lambda).
      TracingLayerUse = {
        resources = ["arn:aws:lambda:${var.region}:615299751070:layer:AWSOpenTelemetryDistroPython:*"]
        actions   = ["lambda:GetLayerVersion"]
      }
    }

    # No glue:DeleteDatabase and nothing on tables: the data load makes those, with
    # the owner's credentials.
    manage-portfolio-analytics = {
      LakeBucketsManage = {
        resources = local.lake_buckets
        actions   = local.bucket_settings_manage
      }
      WorkgroupManage = {
        resources = local.workgroup_arns
        actions = [
          "athena:CreateWorkGroup",
          "athena:TagResource",
          "athena:UntagResource",
          "athena:UpdateWorkGroup",
        ]
      }
      CatalogManage = {
        resources = local.glue_arns
        actions   = ["glue:CreateDatabase", "glue:TagResource", "glue:UntagResource", "glue:UpdateDatabase"]
      }
    }

    manage-web = {
      SiteBucketManage = {
        resources = [local.site_bucket]
        actions   = local.bucket_settings_manage
      }
      SitePublish = {
        resources = ["${local.site_bucket}/*"]
        actions   = ["s3:DeleteObject", "s3:PutObject", "s3:PutObjectTagging"]
      }
      EdgeCreate = {
        # Creating supports no resource-level permissions for any of these.
        resources = ["*"]
        actions = [
          "cloudfront:CreateDistribution",
          "cloudfront:CreateFunction",
          "cloudfront:CreateOriginAccessControl",
          "cloudfront:CreateOriginRequestPolicy",
          "cloudfront:CreateResponseHeadersPolicy",
        ]
      }
      DistributionsManage = {
        resources = local.distribution_arns
        actions = [
          "cloudfront:CreateInvalidation",
          "cloudfront:DeleteDistribution",
          "cloudfront:TagResource",
          "cloudfront:UntagResource",
          "cloudfront:UpdateDistribution",
        ]
      }
      EdgeFunctionsManage = {
        resources = local.edge_function_arns
        actions = [
          "cloudfront:DeleteFunction",
          "cloudfront:PublishFunction",
          "cloudfront:TagResource",
          "cloudfront:UntagResource",
          "cloudfront:UpdateFunction",
        ]
      }
      EdgeSettingsManage = {
        resources = local.edge_settings_arns
        actions = [
          "cloudfront:DeleteOriginAccessControl",
          "cloudfront:DeleteOriginRequestPolicy",
          "cloudfront:DeleteResponseHeadersPolicy",
          "cloudfront:UpdateOriginAccessControl",
          "cloudfront:UpdateOriginRequestPolicy",
          "cloudfront:UpdateResponseHeadersPolicy",
        ]
      }
    }
  }

  ci_stack_policies = merge(local.ci_read_policies, local.ci_manage_policies)
  ci_stack_policy_attachments = merge(
    { for name in keys(local.ci_read_policies) : "plan/${name}" => { role = "plan", policy = name } },
    { for name in keys(local.ci_stack_policies) : "apply/${name}" => { role = "apply", policy = name } },
  )
}

data "aws_iam_policy_document" "ci_stack" {
  for_each = local.ci_stack_policies

  dynamic "statement" {
    for_each = each.value

    content {
      sid       = statement.key
      effect    = "Allow"
      actions   = statement.value.actions
      resources = statement.value.resources

      dynamic "condition" {
        for_each = try(statement.value.conditions, [])

        content {
          test     = condition.value.test
          variable = condition.value.variable
          values   = condition.value.values
        }
      }
    }
  }
}

resource "aws_iam_policy" "ci_stack" {
  for_each = local.ci_stack_policies

  name        = "${local.name_prefix}-ci-${each.key}"
  description = "GitHub Actions: ${each.key}"
  policy      = data.aws_iam_policy_document.ci_stack[each.key].json

  # The ARN is built from locals, so nothing else orders this after the apply role's
  # own policy.
  depends_on = [aws_iam_role_policy.ci]
}

resource "aws_iam_role_policy_attachment" "ci_stack" {
  for_each = local.ci_stack_policy_attachments

  role       = aws_iam_role.ci[each.value.role].name
  policy_arn = aws_iam_policy.ci_stack[each.value.policy].arn
}
