# Offline: every run plans against a mocked AWS provider, so no credentials
# and no AWS calls are needed.

mock_provider "aws" {
  # aws_iam_role_policy validates its JSON at plan; a mocked random string
  # fails that. Assertions read the documents' statements, not this JSON.
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{}" }
  }
  # Attributes the provider validates as ARNs need ARN-shaped mock values.
  mock_resource "aws_sns_topic" {
    defaults = { arn = "arn:aws:sns:us-east-1:123456789012:mock" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/mock" }
  }
}

# Inputs: tests/terraform.tfvars (shared by every test file).

run "state_bucket_is_encrypted_with_its_own_kms_key" {
  command = plan

  assert {
    condition     = one(aws_s3_bucket_server_side_encryption_configuration.state.rule).apply_server_side_encryption_by_default[0].sse_algorithm == "aws:kms"
    error_message = "State bucket must use SSE-KMS."
  }

  assert {
    condition     = one(aws_s3_bucket_server_side_encryption_configuration.state.rule).apply_server_side_encryption_by_default[0].kms_master_key_id == aws_kms_key.state.arn
    error_message = "State bucket must use the stack's customer managed key, not aws/s3."
  }

  assert {
    condition     = aws_kms_key.state.enable_key_rotation
    error_message = "The state key must rotate."
  }
}

run "state_bucket_blocks_all_public_access" {
  command = plan

  assert {
    condition = alltrue([
      aws_s3_bucket_public_access_block.state.block_public_acls,
      aws_s3_bucket_public_access_block.state.block_public_policy,
      aws_s3_bucket_public_access_block.state.ignore_public_acls,
      aws_s3_bucket_public_access_block.state.restrict_public_buckets,
    ])
    error_message = "All four Block Public Access settings must be on."
  }

  assert {
    condition     = one(aws_s3_bucket_ownership_controls.state.rule).object_ownership == "BucketOwnerEnforced"
    error_message = "ACLs must be disabled (BucketOwnerEnforced)."
  }
}

run "state_bucket_denies_requests_without_tls" {
  command = plan

  assert {
    condition = anytrue([
      for s in data.aws_iam_policy_document.state_bucket.statement :
      s.effect == "Deny"
      && s.actions == toset(["s3:*"])
      && anytrue([
        for c in s.condition :
        c.test == "Bool" && c.variable == "aws:SecureTransport" && c.values == tolist(["false"])
      ])
    ])
    error_message = "The bucket policy must deny every request with aws:SecureTransport = false."
  }
}

run "state_bucket_is_limited_to_the_sso_admin_and_tofu_ci_roles" {
  command = plan

  # Story 61: deny everyone except the owner's SSO role, the CI roles that
  # run tofu (plan, apply) and the root user as break-glass. The test-runner
  # never touches state.
  assert {
    condition = anytrue([
      for s in data.aws_iam_policy_document.state_bucket.statement :
      s.effect == "Deny"
      && s.actions == toset(["s3:*"])
      && anytrue([
        for c in s.condition :
        c.test == "ArnNotLike"
        && c.variable == "aws:PrincipalArn"
        && toset(c.values) == toset([
          "arn:aws:iam::123456789012:root",
          "arn:aws:iam::123456789012:role/aws-reserved/sso.amazonaws.com/*AWSReservedSSO_AdministratorAccess_*",
          "arn:aws:iam::123456789012:role/aip-c01-capstone-dev-ci-plan",
          "arn:aws:iam::123456789012:role/aip-c01-capstone-dev-ci-apply",
        ])
      ])
    ])
    error_message = "The bucket policy must deny every principal except root, the SSO admin role, and the plan and apply CI roles."
  }
}

run "state_bucket_name_follows_the_environment" {
  command = plan

  assert {
    condition     = aws_s3_bucket.state.bucket == "aip-c01-capstone-dev-tfstate-123456789012"
    error_message = "Bucket name must be <project>-<env>-tfstate-<account id>, matching the backend block."
  }
}

run "state_bucket_expires_old_state_versions" {
  command = plan

  # #65: versioning keeps every state write and every .tflock put/delete; without
  # a rule they pile up forever. Recent history must survive for recovery.
  assert {
    condition = anytrue([
      for r in aws_s3_bucket_lifecycle_configuration.state.rule :
      r.status == "Enabled"
      && one(r.noncurrent_version_expiration).noncurrent_days == 90
      && one(r.noncurrent_version_expiration).newer_noncurrent_versions == 10
    ])
    error_message = "Noncurrent state versions must expire after 90 days, keeping the 10 newest."
  }

  assert {
    condition = anytrue([
      for r in aws_s3_bucket_lifecycle_configuration.state.rule :
      r.status == "Enabled" && one(r.expiration).expired_object_delete_marker
    ])
    error_message = "Delete markers left by released .tflock objects must be removed once alone."
  }
}
