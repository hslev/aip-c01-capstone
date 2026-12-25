# Offline: every run plans against a mocked AWS provider, so no credentials
# and no AWS calls are needed.

mock_provider "aws" {
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{}" }
  }
}

# Inputs: tests/terraform.tfvars (shared by every test file).

run "a_query_cannot_scan_more_than_1_gb_or_choose_its_result_location" {
  command = plan

  assert {
    condition     = one(aws_athena_workgroup.portfolio.configuration).bytes_scanned_cutoff_per_query == 1024 * 1024 * 1024
    error_message = "Each query must be stopped at 1 GB scanned."
  }

  assert {
    condition     = one(aws_athena_workgroup.portfolio.configuration).enforce_workgroup_configuration
    error_message = "Callers must not override the workgroup's settings."
  }

  assert {
    condition     = one(one(aws_athena_workgroup.portfolio.configuration).result_configuration).output_location == "s3://aip-c01-capstone-dev-portfolio-athena-123456789012/results/"
    error_message = "Results must go to the results bucket."
  }

  assert {
    condition     = one(one(aws_athena_workgroup.portfolio.configuration).engine_version).selected_engine_version == "Athena engine version 3"
    error_message = "The Iceberg CTAS needs engine version 3."
  }
}

run "query_results_expire_after_a_week" {
  command = plan

  assert {
    condition     = aws_s3_bucket_lifecycle_configuration.athena_results.rule[0].expiration[0].days == 7
    error_message = "Results are copies of the data; they must expire after 7 days."
  }
}

run "names_are_the_ones_the_admin_cli_looks_for" {
  command = plan

  assert {
    condition     = aws_s3_bucket.lake.bucket == "aip-c01-capstone-dev-portfolio-lake-123456789012"
    error_message = "The admin CLI (compose.py) builds the lake bucket's name from this convention."
  }

  assert {
    condition = (
      aws_athena_workgroup.portfolio.name == "portfolio" &&
      aws_glue_catalog_database.portfolio_raw.name == "portfolio_raw" &&
      aws_glue_catalog_database.portfolio.name == "portfolio"
    )
    error_message = "The admin CLI's settings and SQL name this workgroup and these databases."
  }
}
