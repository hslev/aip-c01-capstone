# What Bedrock Data Automation reads out of a Proof of Loss. The blueprint is generated
# from the field definition in claims_handling.domain: change that, then `mise run gen`.

resource "aws_bedrockdataautomation_blueprint" "proof_of_loss" {
  name   = "${local.name_prefix}-proof-of-loss"
  type   = "DOCUMENT"
  schema = file("${path.module}/blueprints/proof-of-loss.json")
}

resource "aws_bedrockdataautomation_project" "proof_of_loss" {
  name        = "${local.name_prefix}-proof-of-loss"
  description = "Reads the fields of an uploaded Proof of Loss"
  type        = "ASYNC"

  custom_output_configuration {
    blueprint {
      blueprint_arn   = aws_bedrockdataautomation_blueprint.proof_of_loss.arn
      blueprint_stage = "LIVE"
    }
  }

  # A document always gets a standard output too. This is the smallest one that still
  # has the page text and boxes the redacted copy needs (#115).
  standard_output_configuration {
    document {
      extraction {
        granularity {
          types = ["PAGE"]
        }
        bounding_box {
          state = "ENABLED"
        }
      }
      output_format {
        text_format {
          types = ["MARKDOWN"]
        }
        additional_file_format {
          state = "DISABLED"
        }
      }
    }
  }
}

locals {
  # The US cross-Region profile, the only kind BDA has. It may run a job in any of
  # these Regions, and IAM checks the profile's ARN in the one it picks.
  data_automation_profile     = "data-automation-profile/us.data-automation-v1"
  data_automation_regions     = ["us-east-1", "us-east-2", "us-west-1", "us-west-2"]
  data_automation_profile_arn = "arn:aws:bedrock:${var.region}:${var.aws_account_id}:${local.data_automation_profile}"

  # A job's id is only known once it has started.
  data_automation_jobs = "arn:aws:bedrock:${var.region}:${var.aws_account_id}:data-automation-invocation/*"
}
