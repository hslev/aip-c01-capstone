# The document pipeline: one task Lambda per step, each with a role of its own. The
# state machine that calls them is in state_machine.tf.

locals {
  # Every function gets every setting; its role decides what it can use.
  pipeline_environment = merge(local.database_environment, {
    CLAIMS_HANDLING_INTAKE_BUCKET               = aws_s3_bucket.intake.bucket
    CLAIMS_HANDLING_DATA_AUTOMATION_PROJECT_ARN = aws_bedrockdataautomation_project.proof_of_loss.arn
    CLAIMS_HANDLING_DATA_AUTOMATION_PROFILE_ARN = local.data_automation_profile_arn
    CLAIMS_HANDLING_PAGE_LIMIT                  = tostring(var.page_limit)
    CLAIMS_HANDLING_USER_POOL_ID                = module.foundation.user_pool_id
    # Only the migrator's role can use it.
    CLAIMS_HANDLING_POLICY_INDEX_SECRET_ARN = aws_secretsmanager_secret.policy_index.arn
  })

  # Nothing reads the last one: it makes a step wait for the migrations (see api.tf).
  # The migrator itself can't wait for them.
  step_environment = merge(local.pipeline_environment, {
    CLAIMS_HANDLING_MIGRATIONS = aws_lambda_invocation.migrate.triggers["migrations"]
  })

  steps = {
    receive_upload = {
      policy_json = data.aws_iam_policy_document.receive_upload.json
      memory_size = 512
    }
    # A 10 MB PDF is opened in memory.
    start_extraction = {
      policy_json = data.aws_iam_policy_document.start_extraction.json
      memory_size = 1024
    }
    check_extraction = {
      policy_json = data.aws_iam_policy_document.check_extraction.json
      memory_size = 512
    }
    redact_document = {
      policy_json = data.aws_iam_policy_document.redact_document.json
      memory_size = 512
    }
    record_extraction = {
      policy_json = data.aws_iam_policy_document.record_extraction.json
      memory_size = 512
    }
  }
}

module "step" {
  source   = "../../modules/python-lambda"
  for_each = local.steps

  name    = "${local.name_prefix}-${replace(each.key, "_", "-")}"
  handler = "claims_handling_pipeline.${each.key}.handler"
  artifact = {
    filename = var.pipeline_zip
    # try(): tflint evaluates the default path without the zip being built.
    source_code_hash = try(filebase64sha256(var.pipeline_zip), "")
  }
  policy_json           = each.value.policy_json
  environment_variables = local.step_environment
  settings              = { timeout = 60, memory_size = each.value.memory_size }
}

# BDA reads the document and writes its output with the rights of whoever starts the
# job, so this role needs both.
data "aws_iam_policy_document" "start_extraction" {
  statement {
    sid       = "ReadUploads"
    effect    = "Allow"
    actions   = ["s3:GetObject", "s3:GetObjectVersion"]
    resources = [local.intake_objects.uploads]
  }

  statement {
    sid       = "WriteExtractionOutput"
    effect    = "Allow"
    actions   = ["s3:GetObject", "s3:PutObject"]
    resources = [local.intake_objects.extraction]
  }

  # Without it S3 answers 403 instead of 404 for a document that is gone.
  statement {
    sid       = "TellMissingFromForbidden"
    effect    = "Allow"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.intake.arn]
  }

  # Since the end of December 2026 BDA also checks the job it is about to make, which
  # AWS's service authorization reference doesn't list for this action.
  statement {
    sid     = "StartExtractionJobs"
    effect  = "Allow"
    actions = ["bedrock:InvokeDataAutomationAsync"]
    resources = concat(
      [aws_bedrockdataautomation_project.proof_of_loss.arn, local.data_automation_jobs],
      [for region in local.data_automation_regions : "arn:aws:bedrock:${region}:${var.aws_account_id}:${local.data_automation_profile}"],
    )
  }
}

data "aws_iam_policy_document" "receive_upload" {
  source_policy_documents = [data.aws_iam_policy_document.database_access.json]

  statement {
    sid       = "AnnounceStates"
    effect    = "Allow"
    actions   = ["events:PutEvents"]
    resources = [local.default_bus_arn]
  }
}

data "aws_iam_policy_document" "check_extraction" {
  statement {
    sid       = "ReadJobStatus"
    effect    = "Allow"
    actions   = ["bedrock:GetDataAutomationStatus"]
    resources = [local.data_automation_jobs]
  }
}

# The only role that may call Comprehend. It has no way to the database: the next step
# records what it returns.
data "aws_iam_policy_document" "redact_document" {
  statement {
    sid       = "ReadExtractionOutput"
    effect    = "Allow"
    actions   = ["s3:GetObject"]
    resources = [local.intake_objects.extraction]
  }

  statement {
    sid       = "WriteRedactedCopies"
    effect    = "Allow"
    actions   = ["s3:PutObject"]
    resources = [local.intake_objects.redacted]
  }

  # Comprehend has no resource to name for this call.
  statement {
    sid       = "FindPersonalDetails"
    effect    = "Allow"
    actions   = ["comprehend:DetectPiiEntities"]
    resources = ["*"]
  }
}

data "aws_iam_policy_document" "record_extraction" {
  source_policy_documents = [data.aws_iam_policy_document.database_access.json]

  statement {
    sid       = "ReadExtractionOutput"
    effect    = "Allow"
    actions   = ["s3:GetObject"]
    resources = [local.intake_objects.extraction]
  }

  # A run whose Claim has moved on without it ends itself.
  statement {
    sid       = "EndItsOwnRun"
    effect    = "Allow"
    actions   = ["states:SendTaskSuccess"]
    resources = [local.state_machine_arn]
  }

  statement {
    sid       = "AnnounceStates"
    effect    = "Allow"
    actions   = ["events:PutEvents"]
    resources = [local.default_bus_arn]
  }
}
