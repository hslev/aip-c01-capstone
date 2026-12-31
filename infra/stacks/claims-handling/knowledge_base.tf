# The Policy's search index (#172, ADR 0003 of this context): a Bedrock Knowledge Base
# that keeps its vectors in the Claims database, in the schema policy_kb.

locals {
  # The code stores them there (claims_handling.adapters.knowledge_base), and a test
  # compares the two.
  passages_prefix = "passages/"

  embedding_model_arn = "arn:aws:bedrock:${var.region}::foundation-model/amazon.titan-embed-text-v2:0"
  reranker_arn        = "arn:aws:bedrock:${var.region}::foundation-model/cohere.rerank-v3-5:0"
}

# The login of a user that reaches policy_kb and no Claim. Empty here: the migrator makes
# the password, so it is never in the state. Bedrock takes a login only from Secrets
# Manager (ADR 0005). No recovery window: nothing is lost, and a deleted secret would
# keep its name for days.
resource "aws_secretsmanager_secret" "policy_index" {
  name                    = "${local.name_prefix}-policy-index"
  description             = "Database login of the Policy's search index; the migrator writes it"
  recovery_window_in_days = 0
}

data "aws_iam_policy_document" "knowledge_base_assume" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["bedrock.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [var.aws_account_id]
    }
    # Its id is made after the role.
    condition {
      test     = "ArnLike"
      variable = "aws:SourceArn"
      values   = ["arn:aws:bedrock:${var.region}:${var.aws_account_id}:knowledge-base/*"]
    }
  }
}

resource "aws_iam_role" "knowledge_base" {
  name               = "${local.name_prefix}-knowledge-base"
  description        = "What Bedrock may use to index and search the Policy"
  assume_role_policy = data.aws_iam_policy_document.knowledge_base_assume.json
}

# Starting an ingestion passes no role, so whoever may start one can have Bedrock read
# all that this role can: keep it to the passages.
data "aws_iam_policy_document" "knowledge_base" {
  statement {
    sid       = "ReadPassages"
    effect    = "Allow"
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.agent.arn}/${local.passages_prefix}*"]
  }

  statement {
    sid       = "FindPassages"
    effect    = "Allow"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.agent.arn]
  }

  statement {
    sid       = "CallModels"
    effect    = "Allow"
    actions   = ["bedrock:InvokeModel"]
    resources = [local.embedding_model_arn, local.reranker_arn]
  }

  # bedrock:Rerank supports no resource-level permissions; CallModels names the model.
  statement {
    sid       = "Rerank"
    effect    = "Allow"
    actions   = ["bedrock:Rerank"]
    resources = ["*"]
  }

  statement {
    sid    = "UseIndex"
    effect = "Allow"
    actions = [
      "rds-data:BatchExecuteStatement",
      "rds-data:ExecuteStatement",
      "rds:DescribeDBClusters",
    ]
    resources = [aws_rds_cluster.claims.arn]
  }

  statement {
    sid       = "ReadPolicyIndexPassword"
    effect    = "Allow"
    actions   = ["secretsmanager:GetSecretValue"]
    resources = [aws_secretsmanager_secret.policy_index.arn]
  }
}

resource "aws_iam_role_policy" "knowledge_base" {
  name   = "knowledge-base"
  role   = aws_iam_role.knowledge_base.name
  policy = data.aws_iam_policy_document.knowledge_base.json
}

resource "aws_bedrockagent_knowledge_base" "policy" {
  name        = "${local.name_prefix}-policy"
  description = "The Policy's passages, each with its clause ids"
  role_arn    = aws_iam_role.knowledge_base.arn

  knowledge_base_configuration {
    type = "VECTOR"

    vector_knowledge_base_configuration {
      embedding_model_arn = local.embedding_model_arn

      embedding_model_configuration {
        bedrock_embedding_model_configuration {
          # The size of the table's vector column.
          dimensions          = 1024
          embedding_data_type = "FLOAT32"
        }
      }
    }
  }

  storage_configuration {
    type = "RDS"

    rds_configuration {
      resource_arn           = aws_rds_cluster.claims.arn
      credentials_secret_arn = aws_secretsmanager_secret.policy_index.arn
      database_name          = aws_rds_cluster.claims.database_name
      table_name             = "policy_kb.passages"

      field_mapping {
        primary_key_field     = "id"
        vector_field          = "embedding"
        text_field            = "chunks"
        metadata_field        = "metadata"
        custom_metadata_field = "custom_metadata"
      }
    }
  }

  # Bedrock logs in when it makes this: the migrator must have made the table and the
  # password, and the role must have its rights.
  depends_on = [aws_lambda_invocation.migrate, aws_iam_role_policy.knowledge_base]
}

resource "aws_bedrockagent_data_source" "policy" {
  knowledge_base_id = aws_bedrockagent_knowledge_base.policy.id
  name              = "${local.name_prefix}-passages"

  data_source_configuration {
    type = "S3"

    s3_configuration {
      bucket_arn         = aws_s3_bucket.agent.arn
      inclusion_prefixes = [local.passages_prefix]
    }
  }

  # One file is one passage already. Changing this replaces the data source, and then
  # everything is indexed again.
  vector_ingestion_configuration {
    chunking_configuration {
      chunking_strategy = "NONE"
    }
  }
}

# For the evals, which read it by name. No stack does, so it isn't in the contract module.
resource "aws_ssm_parameter" "knowledge_base_id" {
  name = "/${var.project}/${var.environment}/claims-handling/knowledge-base-id"
  type = "String"
  # insecure_value: not a secret, so plans show it.
  insecure_value = aws_bedrockagent_knowledge_base.policy.id
}
