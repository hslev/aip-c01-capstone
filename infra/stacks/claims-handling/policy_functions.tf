# The two functions around the Policy's search index: one asks it, one fills it. Neither
# can reach a Claim: they have the index's own login, not the master's.

locals {
  policy_index_environment = {
    CLAIMS_HANDLING_DATABASE_CLUSTER_ARN    = aws_rds_cluster.claims.arn
    CLAIMS_HANDLING_DATABASE_NAME           = aws_rds_cluster.claims.database_name
    CLAIMS_HANDLING_POLICY_INDEX_SECRET_ARN = aws_secretsmanager_secret.policy_index.arn
    CLAIMS_HANDLING_KNOWLEDGE_BASE_ID       = aws_bedrockagent_knowledge_base.policy.id
    CLAIMS_HANDLING_DATA_SOURCE_ID          = aws_bedrockagent_data_source.policy.data_source_id
    CLAIMS_HANDLING_RERANKER_ARN            = local.reranker_arn
    CLAIMS_HANDLING_AGENT_BUCKET            = aws_s3_bucket.agent.bucket
  }
}

# Bedrock never wakes a paused database in time, so both functions do it themselves.
data "aws_iam_policy_document" "policy_index_database" {
  statement {
    sid       = "WakeDatabase"
    effect    = "Allow"
    actions   = ["rds-data:ExecuteStatement"]
    resources = [aws_rds_cluster.claims.arn]
  }

  statement {
    sid       = "ReadPolicyIndexPassword"
    effect    = "Allow"
    actions   = ["secretsmanager:GetSecretValue"]
    resources = [aws_secretsmanager_secret.policy_index.arn]
  }
}

module "search_policy" {
  source = "../../modules/python-lambda"

  name    = "${local.name_prefix}-search-policy"
  handler = "claims_handling_pipeline.search_policy.handler"
  artifact = {
    filename = var.pipeline_zip
    # try(): tflint evaluates the default path without the zip being built.
    source_code_hash = try(filebase64sha256(var.pipeline_zip), "")
  }
  policy_json           = data.aws_iam_policy_document.search_policy.json
  environment_variables = local.policy_index_environment
  assumable_by          = local.eval_role_arns

  # It waits up to 60 s for a paused cluster, and then the search itself runs. The
  # memory is for the tracing layer.
  settings = { timeout = 150, memory_size = 512 }
}

data "aws_iam_policy_document" "search_policy" {
  source_policy_documents = [data.aws_iam_policy_document.policy_index_database.json]

  statement {
    sid       = "SearchPolicy"
    effect    = "Allow"
    actions   = ["bedrock:Retrieve"]
    resources = [aws_bedrockagent_knowledge_base.policy.arn]
  }
}

module "index_policy" {
  source = "../../modules/python-lambda"

  name    = "${local.name_prefix}-index-policy"
  handler = "claims_handling_pipeline.index_policy.handler"
  artifact = {
    filename = var.pipeline_zip
    # try(): tflint evaluates the default path without the zip being built.
    source_code_hash = try(filebase64sha256(var.pipeline_zip), "")
  }
  policy_json           = data.aws_iam_policy_document.index_policy.json
  environment_variables = local.policy_index_environment

  # The function gives up after 4 min of waiting to start and 4 min of indexing.
  settings = { timeout = 600, memory_size = 512 }
}

data "aws_iam_policy_document" "index_policy" {
  source_policy_documents = [data.aws_iam_policy_document.policy_index_database.json]

  statement {
    sid       = "ReplacePassages"
    effect    = "Allow"
    actions   = ["s3:DeleteObject", "s3:PutObject"]
    resources = ["${aws_s3_bucket.agent.arn}/${local.passages_prefix}*"]
  }

  statement {
    sid       = "FindOldPassages"
    effect    = "Allow"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.agent.arn]
  }

  statement {
    sid    = "IndexPassages"
    effect = "Allow"
    actions = [
      "bedrock:GetIngestionJob",
      "bedrock:ListKnowledgeBaseDocuments",
      "bedrock:StartIngestionJob",
    ]
    resources = [aws_bedrockagent_knowledge_base.policy.arn]
  }
}

# Fails the apply when any passage can't be found by a search. A plan never invokes it.
resource "aws_lambda_invocation" "index_policy" {
  function_name = module.index_policy.function_name
  input         = jsonencode({})

  triggers = {
    passages       = filesha256("${path.module}/../../../backend/claims-handling/core/src/claims_handling/adapters/policy/passages.json")
    knowledge_base = aws_bedrockagent_knowledge_base.policy.id
    data_source    = aws_bedrockagent_data_source.policy.data_source_id
  }

  # Versioning first, so that the first passages have versions too.
  depends_on = [module.index_policy, aws_s3_bucket_versioning.agent]
}
