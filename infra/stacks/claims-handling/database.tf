# The Claims Handling database (#103): Aurora Serverless v2, reached only through
# the Data API (ADR 0005), so it needs no VPC wiring and has no public endpoint.

#trivy:ignore:AWS-0079 -- encrypted with the AWS-managed aws/rds key; a customer-managed one costs money (expires 2027-12-31)
resource "aws_rds_cluster" "claims" {
  cluster_identifier = local.name_prefix
  engine             = "aurora-postgresql"
  engine_mode        = "provisioned"
  # The major only: AWS applies minor versions in the maintenance window. The
  # integration tier's Postgres image has the same major (compose.floci.yaml).
  engine_version = "17"
  database_name  = "claims_handling"

  # RDS makes and rotates the password; the Data API reads it from the secret.
  master_username             = "claims_admin"
  manage_master_user_password = true
  enable_http_endpoint        = true

  # Pauses after five idle minutes and then costs only its storage. Waking takes
  # about 15 s; until then the API answers Unavailable.
  serverlessv2_scaling_configuration {
    min_capacity             = 0
    max_capacity             = 2
    seconds_until_auto_pause = 300
  }

  storage_encrypted         = true
  backup_retention_period   = 1
  copy_tags_to_snapshot     = true
  deletion_protection       = true
  skip_final_snapshot       = false
  final_snapshot_identifier = "${local.name_prefix}-final"

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_rds_cluster_instance" "claims" {
  identifier         = "${local.name_prefix}-1"
  cluster_identifier = aws_rds_cluster.claims.id
  engine             = aws_rds_cluster.claims.engine
  engine_version     = aws_rds_cluster.claims.engine_version
  instance_class     = "db.serverless"
}

# The database rights of a function: this cluster, this secret, nothing else.
data "aws_iam_policy_document" "database_access" {
  statement {
    sid    = "RunStatements"
    effect = "Allow"
    actions = [
      "rds-data:BeginTransaction",
      "rds-data:CommitTransaction",
      "rds-data:ExecuteStatement",
      "rds-data:RollbackTransaction",
    ]
    resources = [aws_rds_cluster.claims.arn]
  }

  statement {
    sid       = "ReadDatabasePassword"
    effect    = "Allow"
    actions   = ["secretsmanager:GetSecretValue"]
    resources = [one(aws_rds_cluster.claims.master_user_secret).secret_arn]
  }
}
