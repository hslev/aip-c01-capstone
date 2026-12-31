# Offline: every run plans against a mocked AWS provider, so no credentials
# and no AWS calls are needed.

mock_provider "aws" {
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{}" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/mock" }
  }
  # A real plan doesn't know these yet; the mock would leave the secret out.
  mock_resource "aws_rds_cluster" {
    defaults = {
      arn                = "arn:aws:rds:us-east-1:123456789012:cluster:claims"
      master_user_secret = [{ secret_arn = "arn:aws:secretsmanager:us-east-1:123456789012:secret:claims", kms_key_id = "mock", secret_status = "active" }]
    }
  }
  mock_resource "aws_secretsmanager_secret" {
    defaults = { arn = "arn:aws:secretsmanager:us-east-1:123456789012:secret:policy-index" }
  }
  mock_resource "aws_bedrockagent_knowledge_base" {
    defaults = { arn = "arn:aws:bedrock:us-east-1:123456789012:knowledge-base/MOCKKB0001", id = "MOCKKB0001" }
  }
  mock_resource "aws_bedrockagent_data_source" {
    defaults = { data_source_id = "MOCKDS0001" }
  }
  mock_resource "aws_bedrockagentcore_policy_engine" {
    defaults = {
      policy_engine_arn = "arn:aws:bedrock-agentcore:us-east-1:123456789012:policy-engine/mock-a1b2c3d4e5"
      policy_engine_id  = "mock-a1b2c3d4e5"
    }
  }
  mock_resource "aws_bedrockagentcore_gateway" {
    defaults = {
      gateway_arn = "arn:aws:bedrock-agentcore:us-east-1:123456789012:gateway/mock-a1b2c3d4e5"
      gateway_id  = "mock-a1b2c3d4e5"
      gateway_url = "https://mock-a1b2c3d4e5.gateway.bedrock-agentcore.us-east-1.amazonaws.com/mcp"
    }
  }
  mock_resource "aws_dynamodb_table" {
    defaults = { arn = "arn:aws:dynamodb:us-east-1:123456789012:table/idempotency" }
  }
  mock_resource "aws_cloudwatch_log_group" {
    defaults = { arn = "arn:aws:logs:us-east-1:123456789012:log-group:mock" }
  }
  mock_resource "aws_s3_bucket" {
    defaults = { arn = "arn:aws:s3:::intake" }
  }
  mock_resource "aws_bedrockdataautomation_blueprint" {
    defaults = { arn = "arn:aws:bedrock:us-east-1:123456789012:blueprint/mock" }
  }
  mock_resource "aws_bedrockdataautomation_project" {
    defaults = { arn = "arn:aws:bedrock:us-east-1:123456789012:data-automation-project/mock" }
  }
  mock_resource "aws_lambda_function" {
    defaults = { arn = "arn:aws:lambda:us-east-1:123456789012:function:mock" }
  }
  mock_resource "aws_sfn_state_machine" {
    defaults = { arn = "arn:aws:states:us-east-1:123456789012:stateMachine:mock" }
  }
  mock_resource "aws_cloudwatch_event_rule" {
    defaults = { arn = "arn:aws:events:us-east-1:123456789012:rule/mock" }
  }
  mock_resource "aws_sqs_queue" {
    defaults = {
      arn = "arn:aws:sqs:us-east-1:123456789012:mock"
      url = "https://sqs.us-east-1.amazonaws.com/123456789012/mock"
    }
  }
  mock_resource "aws_apigatewayv2_api" {
    defaults = {
      id            = "mocklive"
      execution_arn = "arn:aws:execute-api:us-east-1:123456789012:mocklive"
    }
  }
  mock_resource "aws_api_gateway_rest_api" {
    defaults = {
      id            = "mockapi"
      execution_arn = "arn:aws:execute-api:us-east-1:123456789012:mockapi"
    }
  }
}

# The provider makes this name.
override_resource {
  target = aws_s3_bucket.intake
  values = { arn = "arn:aws:s3:::intake", bucket = "mock-intake" }
}

override_resource {
  target = aws_s3_bucket.agent
  values = { arn = "arn:aws:s3:::agent" }
}

# What the foundation stack would publish.
override_module {
  target = module.foundation
  outputs = {
    user_pool_id        = "us-east-1_mockpool"
    web_client_id       = "mock-web-client"
    machine_client_id   = "mock-machine-client"
    auth_domain         = "auth.example.com"
    issuer              = "https://cognito-idp.us-east-1.amazonaws.com/us-east-1_mockpool"
    ops_alarm_topic_arn = "arn:aws:sns:us-east-1:123456789012:aip-c01-capstone-dev-ops-alarm"
  }
}

# Inputs: tests/terraform.tfvars (shared by every test file).

# The Policy's search index (#172): one more database login, two functions, and the role
# Bedrock works with. Expected values come from the ticket and ADR 0003 of this context.

run "the_password_is_made_by_the_migrator_and_is_not_in_the_state" {
  command = plan

  # A version made here would put the password in the state.
  assert {
    condition     = length(regexall("aws_secretsmanager_secret_version|aws_secretsmanager_random_password|random_password", join("", [for name in fileset(".", "*.tf") : file(name)]))) == 0 && aws_secretsmanager_secret.policy_index.name != null
    error_message = "OpenTofu must make the secret empty."
  }

  assert {
    condition = { for s in data.aws_iam_policy_document.migrator.statement : s.sid => { actions = s.actions, resources = s.resources } } == {
      KeepPolicyIndexPassword = {
        actions   = toset(["secretsmanager:GetSecretValue", "secretsmanager:PutSecretValue"])
        resources = toset(["arn:aws:secretsmanager:us-east-1:123456789012:secret:policy-index"])
      }
    }
    error_message = "Besides the database, the migrator may keep this one password."
  }

  assert {
    condition     = aws_lambda_invocation.migrate.triggers["policy_index_login"] == "arn:aws:secretsmanager:us-east-1:123456789012:secret:policy-index"
    error_message = "A new, empty secret must get its password in the same apply."
  }
}

# The master login reads every Claim; this one reads the Policy's index.
run "bedrock_and_the_two_functions_have_the_policy_login_only" {
  command = plan

  assert {
    condition = alltrue([
      for document in [data.aws_iam_policy_document.policy_index_database, data.aws_iam_policy_document.knowledge_base] :
      toset(flatten([for s in document.statement : s.resources if contains(s.actions, "secretsmanager:GetSecretValue")]))
      == toset(["arn:aws:secretsmanager:us-east-1:123456789012:secret:policy-index"])
    ])
    error_message = "They must read the login of the index, and no other secret."
  }

  assert {
    condition = alltrue([
      for function in [module.search_policy, module.index_policy] :
      !contains(keys(function.environment_variables), "CLAIMS_HANDLING_DATABASE_SECRET_ARN")
      && function.environment_variables["CLAIMS_HANDLING_POLICY_INDEX_SECRET_ARN"] == "arn:aws:secretsmanager:us-east-1:123456789012:secret:policy-index"
    ])
    error_message = "Neither function may be told about the master login."
  }

  # Every other document that lets a role read a secret.
  assert {
    condition = alltrue(flatten([
      for document in [
        data.aws_iam_policy_document.database_access,
        data.aws_iam_policy_document.start_extraction,
        data.aws_iam_policy_document.check_extraction,
        data.aws_iam_policy_document.redact_document,
        data.aws_iam_policy_document.record_extraction,
        data.aws_iam_policy_document.receive_upload,
        data.aws_iam_policy_document.sweeper,
        data.aws_iam_policy_document.api,
      ] : [for s in document.statement : !contains(s.resources, "arn:aws:secretsmanager:us-east-1:123456789012:secret:policy-index")]
    ]))
    error_message = "No other function may read the login of the index."
  }
}

run "the_search_can_ask_the_policy_and_nothing_else" {
  command = plan

  assert {
    condition = { for s in data.aws_iam_policy_document.search_policy.statement : one(s.actions) => one(s.resources) } == {
      "bedrock:Retrieve" = "arn:aws:bedrock:us-east-1:123456789012:knowledge-base/MOCKKB0001"
    }
    error_message = "Besides waking the database, a search may ask this Knowledge Base."
  }

  assert {
    condition = { for s in data.aws_iam_policy_document.policy_index_database.statement : one(s.actions) => one(s.resources) } == {
      "rds-data:ExecuteStatement"     = "arn:aws:rds:us-east-1:123456789012:cluster:claims"
      "secretsmanager:GetSecretValue" = "arn:aws:secretsmanager:us-east-1:123456789012:secret:policy-index"
    }
    error_message = "Waking the database takes one statement with the login of the index."
  }

  assert {
    condition     = module.search_policy.handler == "claims_handling_pipeline.search_policy.handler"
    error_message = "It must run the pipeline deployable's search."
  }
}

run "the_ingestion_writes_passages_and_nothing_else" {
  command = plan

  assert {
    condition = { for s in data.aws_iam_policy_document.index_policy.statement : s.sid => { actions = s.actions, resources = s.resources } } == {
      ReplacePassages = {
        actions   = toset(["s3:DeleteObject", "s3:PutObject"])
        resources = toset(["arn:aws:s3:::agent/passages/*"])
      }
      FindOldPassages = {
        actions   = toset(["s3:ListBucket"])
        resources = toset(["arn:aws:s3:::agent"])
      }
      IndexPassages = {
        actions   = toset(["bedrock:GetIngestionJob", "bedrock:ListKnowledgeBaseDocuments", "bedrock:StartIngestionJob"])
        resources = toset(["arn:aws:bedrock:us-east-1:123456789012:knowledge-base/MOCKKB0001"])
      }
    }
    error_message = "It may replace the passages and have this Knowledge Base read them."
  }
}

run "the_ingestion_runs_when_the_passages_change" {
  command = plan

  assert {
    condition = aws_lambda_invocation.index_policy.triggers == tomap({
      passages       = filesha256("../../../backend/claims-handling/core/src/claims_handling/adapters/policy/passages.json")
      knowledge_base = "MOCKKB0001"
      data_source    = "MOCKDS0001"
    })
    error_message = "New passages, and an index that is new and so empty, must be indexed in the same apply."
  }

  assert {
    condition     = module.index_policy.handler == "claims_handling_pipeline.index_policy.handler"
    error_message = "It must run the pipeline deployable's ingestion."
  }
}

run "bedrock_reads_the_passages_as_they_are" {
  command = plan

  assert {
    condition     = one(one(aws_bedrockagent_data_source.policy.vector_ingestion_configuration).chunking_configuration).chunking_strategy == "NONE"
    error_message = "Bedrock must not cut a passage, or its parts lose their clause ids."
  }

  assert {
    condition     = one(one(aws_bedrockagent_data_source.policy.data_source_configuration).s3_configuration).inclusion_prefixes == toset(["passages/"])
    error_message = "Bedrock must index the passages, and nothing else that is in the bucket."
  }

  assert {
    condition     = strcontains(file("../../../backend/claims-handling/core/src/claims_handling/adapters/knowledge_base/index.py"), "_PREFIX = \"${local.passages_prefix}\"")
    error_message = "The code must store the passages where Bedrock looks."
  }

  assert {
    condition = (
      one(one(aws_bedrockagent_knowledge_base.policy.storage_configuration).rds_configuration).table_name == "policy_kb.passages"
      && one(one(one(aws_bedrockagent_knowledge_base.policy.storage_configuration).rds_configuration).field_mapping).custom_metadata_field == "custom_metadata"
      && one(one(one(one(aws_bedrockagent_knowledge_base.policy.knowledge_base_configuration).vector_knowledge_base_configuration).embedding_model_configuration).bedrock_embedding_model_configuration).dimensions == 1024
    )
    error_message = "The Knowledge Base must fit the table that the migration makes."
  }
}

run "bedrocks_role_reads_the_passages_and_calls_two_models" {
  command = plan

  assert {
    condition = { for s in data.aws_iam_policy_document.knowledge_base.statement : s.sid => { actions = s.actions, resources = s.resources } if s.sid != "ReadPolicyIndexPassword" } == {
      ReadPassages = {
        actions   = toset(["s3:GetObject"])
        resources = toset(["arn:aws:s3:::agent/passages/*"])
      }
      FindPassages = {
        actions   = toset(["s3:ListBucket"])
        resources = toset(["arn:aws:s3:::agent"])
      }
      CallModels = {
        actions = toset(["bedrock:InvokeModel"])
        resources = toset([
          "arn:aws:bedrock:us-east-1::foundation-model/amazon.titan-embed-text-v2:0",
          "arn:aws:bedrock:us-east-1::foundation-model/cohere.rerank-v3-5:0",
        ])
      }
      Rerank = {
        actions   = toset(["bedrock:Rerank"])
        resources = toset(["*"])
      }
      UseIndex = {
        actions   = toset(["rds-data:BatchExecuteStatement", "rds-data:ExecuteStatement", "rds:DescribeDBClusters"])
        resources = toset(["arn:aws:rds:us-east-1:123456789012:cluster:claims"])
      }
    }
    error_message = "Whoever starts an ingestion works with this role, so it may read the passages only."
  }

  # Without both, a Knowledge Base of another account could use the role.
  assert {
    condition = { for c in one(data.aws_iam_policy_document.knowledge_base_assume.statement).condition : c.variable => c.values } == {
      "aws:SourceAccount" = tolist(["123456789012"])
      "aws:SourceArn"     = tolist(["arn:aws:bedrock:us-east-1:123456789012:knowledge-base/*"])
    }
    error_message = "Only this account's Knowledge Bases may use the role."
  }
}

run "the_agent_bucket_is_private_and_versioned" {
  command = plan

  assert {
    condition = (
      aws_s3_bucket_public_access_block.agent.block_public_acls
      && aws_s3_bucket_public_access_block.agent.block_public_policy
      && aws_s3_bucket_public_access_block.agent.ignore_public_acls
      && aws_s3_bucket_public_access_block.agent.restrict_public_buckets
    )
    error_message = "The bucket must block public access in all four ways."
  }

  assert {
    condition     = one(aws_s3_bucket_versioning.agent.versioning_configuration).status == "Enabled"
    error_message = "The bucket must keep old versions."
  }

  assert {
    condition     = one(data.aws_iam_policy_document.agent_bucket.statement).effect == "Deny" && one(one(data.aws_iam_policy_document.agent_bucket.statement).condition).variable == "aws:SecureTransport"
    error_message = "The bucket must refuse plain HTTP."
  }
}

# cost-guard finds the roles it stops by this tag. A mocked provider fills in no default
# tags, so this reads the provider's block, and that no role replaces what it sets.
run "every_new_role_has_the_project_tag" {
  command = plan

  assert {
    condition     = can(regex("default_tags \\{\\s+tags = \\{\\s+Project\\s+= var\\.project\\s", file("providers.tf"))) && var.project == "aip-c01-capstone"
    error_message = "The provider must give every resource the Project tag."
  }

  assert {
    condition = alltrue([
      for text in [file("knowledge_base.tf"), file("../../modules/python-lambda/main.tf")] : !can(regex("\\stags\\s+=", text))
    ]) && aws_iam_role.knowledge_base.tags == null
    error_message = "A role must not set tags of its own, which could replace the Project tag."
  }
}

run "the_evals_can_find_the_knowledge_base" {
  command = plan

  assert {
    condition     = aws_ssm_parameter.knowledge_base_id.name == "/aip-c01-capstone/dev/claims-handling/knowledge-base-id" && aws_ssm_parameter.knowledge_base_id.insecure_value == "MOCKKB0001"
    error_message = "The Knowledge Base's id must be published under the stack's own path."
  }
}
