# Offline: every run plans against a mocked AWS provider, so no credentials
# and no AWS calls are needed.

mock_provider "aws" {
  # Assertions read the documents' statements, not this JSON.
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{}" }
  }
}

# Inputs: tests/terraform.tfvars (shared by every test file).

run "both_buckets_are_private_and_encrypted" {
  command = plan

  assert {
    condition = alltrue([
      for b in [aws_s3_bucket_public_access_block.lake, aws_s3_bucket_public_access_block.athena_results] :
      b.block_public_acls && b.block_public_policy && b.ignore_public_acls && b.restrict_public_buckets
    ])
    error_message = "All four Block Public Access settings must be on, on both buckets."
  }

  assert {
    condition = (
      toset(keys(aws_s3_bucket_ownership_controls.this)) == toset(["athena_results", "lake"]) &&
      toset(keys(aws_s3_bucket_server_side_encryption_configuration.this)) == toset(["athena_results", "lake"])
    )
    error_message = "Both buckets must get the shared hardening."
  }

  assert {
    condition = alltrue([
      for b in aws_s3_bucket_ownership_controls.this : one(b.rule).object_ownership == "BucketOwnerEnforced"
    ])
    error_message = "ACLs must be disabled (BucketOwnerEnforced)."
  }

  # The CLI compares a snapshot's ETag with the pinned MD5; only SSE-S3 keeps
  # the ETag an MD5.
  assert {
    condition = alltrue([
      for b in aws_s3_bucket_server_side_encryption_configuration.this :
      one(b.rule).apply_server_side_encryption_by_default[0].sse_algorithm == "AES256"
    ])
    error_message = "Both buckets must use SSE-S3."
  }
}

run "both_buckets_deny_requests_without_tls" {
  command = plan

  assert {
    condition = alltrue([
      for document in [data.aws_iam_policy_document.lake, data.aws_iam_policy_document.athena_results] :
      anytrue([
        for s in document.statement :
        s.effect == "Deny"
        && s.actions == toset(["s3:*"])
        && anytrue([
          for c in s.condition :
          c.test == "Bool" && c.variable == "aws:SecureTransport" && c.values == tolist(["false"])
        ])
      ])
    ])
    error_message = "Both bucket policies must deny every request with aws:SecureTransport = false."
  }
}

run "raw_snapshots_cannot_be_deleted_or_replaced" {
  command = plan

  override_resource {
    target = aws_s3_bucket.lake
    values = { arn = "arn:aws:s3:::lake" }
  }

  assert {
    condition = anytrue([
      for s in data.aws_iam_policy_document.lake.statement :
      s.effect == "Deny"
      && s.actions == toset(["s3:DeleteObject", "s3:DeleteObjectVersion"])
      && s.resources == toset(["arn:aws:s3:::lake/raw/*"])
      && one(s.principals).identifiers == toset(["*"])
      && length(s.condition) == 0
    ])
    error_message = "Nobody may delete an object, or a version of one, under raw/."
  }

  assert {
    condition = anytrue([
      for s in data.aws_iam_policy_document.lake.statement :
      s.effect == "Deny"
      && s.actions == toset(["s3:PutObject"])
      && s.resources == toset(["arn:aws:s3:::lake/raw/*"])
      && one(s.principals).identifiers == toset(["*"])
      && anytrue([
        for c in s.condition :
        c.test == "Null" && c.variable == "s3:if-none-match" && c.values == tolist(["true"])
      ])
    ])
    error_message = "A write under raw/ must be conditional, so it can't replace a snapshot."
  }

  assert {
    condition     = aws_s3_bucket_versioning.lake.versioning_configuration[0].status == "Enabled"
    error_message = "The lake bucket must be versioned."
  }

  # Only the abort rule may cover the whole bucket: it touches no finished object.
  assert {
    condition = alltrue([
      for rule in aws_s3_bucket_lifecycle_configuration.lake.rule :
      try(rule.filter[0].prefix, "") == "iceberg/" || (
        length(rule.expiration) == 0 &&
        length(rule.noncurrent_version_expiration) == 0 &&
        length(rule.transition) == 0
      )
    ])
    error_message = "No lifecycle rule may expire anything outside iceberg/."
  }
}
