terraform {
  # The exact version is pinned in the root mise.toml; this only guards
  # against a binary from outside mise.
  required_version = "~> 1.13"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.75"
    }
  }

  # OpenTofu early evaluation: the key and bucket come from variables, so the
  # environment (from MISE_ENV via TF_VAR_environment) picks the state file.
  # First apply runs with local state, then migrates here (runbook: #57).
  backend "s3" {
    bucket       = "${var.project}-${var.environment}-tfstate-${var.aws_account_id}"
    key          = "${var.environment}/bootstrap.tfstate"
    region       = var.region
    encrypt      = true
    use_lockfile = true
  }
}
