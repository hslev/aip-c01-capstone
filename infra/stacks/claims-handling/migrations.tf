# Schema changes land here, during apply, before any code that needs them: every
# function that uses the database depends on the invocation below.

module "migrator" {
  source = "../../modules/python-lambda"

  name    = "${local.name_prefix}-migrator"
  handler = "claims_handling_pipeline.migrator.handler"
  artifact = {
    filename = var.pipeline_zip
    # try(): tflint evaluates the default path without the zip being built.
    source_code_hash = try(filebase64sha256(var.pipeline_zip), "")
  }
  policy_json           = data.aws_iam_policy_document.migrator.json
  environment_variables = local.pipeline_environment

  # A paused cluster has to wake first; the function itself gives up after 3 min.
  # The memory is for the tracing layer.
  settings = { timeout = 300, memory_size = 512 }
}

# It keeps the password of the Policy's search index: makes it once, and gives it to the
# database user on every run, so it has to read it back.
data "aws_iam_policy_document" "migrator" {
  source_policy_documents = [data.aws_iam_policy_document.database_access.json]

  statement {
    sid       = "KeepPolicyIndexPassword"
    effect    = "Allow"
    actions   = ["secretsmanager:GetSecretValue", "secretsmanager:PutSecretValue"]
    resources = [aws_secretsmanager_secret.policy_index.arn]
  }
}

resource "aws_lambda_invocation" "migrate" {
  function_name = module.migrator.function_name
  input         = jsonencode({})

  # atlas.sum covers every migration file, so any change to them runs it again.
  # A plan never invokes it.
  triggers = {
    migrations = filesha256("${path.module}/../../../backend/claims-handling/core/src/claims_handling/adapters/postgres/migrations/atlas.sum")
    cluster    = aws_rds_cluster.claims.cluster_resource_id
    # A new secret is empty until the migrator fills it.
    policy_index_login = aws_secretsmanager_secret.policy_index.arn
  }

  # The Data API needs a running instance, not only the cluster.
  depends_on = [module.migrator, aws_rds_cluster_instance.claims]
}
