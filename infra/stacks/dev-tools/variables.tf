variable "project" {
  description = "Project name; prefixes resource names and fills the Project tag."
  type        = string
  default     = "aip-c01-capstone"
}

variable "environment" {
  description = "Deployment environment, set from MISE_ENV through TF_VAR_environment. Only dev, permanently."
  type        = string

  # Not the same rule as in the other stacks, which wait for prod to exist. Never add
  # to it: this stack hands out other users' tokens
  # (docs/adr/0008-dev-only-infrastructure-in-one-stack.md).
  validation {
    condition     = var.environment == "dev"
    error_message = "The dev-tools stack may exist only in dev, permanently. Leave it out of the deploy of any other environment."
  }
}

variable "aws_account_id" {
  description = "The only account this environment may apply to (allowed_account_ids)."
  type        = string

  validation {
    condition     = can(regex("^[0-9]{12}$", var.aws_account_id))
    error_message = "aws_account_id must be a 12-digit AWS account ID."
  }
}

variable "region" {
  description = "AWS region for the stack and its state bucket."
  type        = string
  default     = "us-east-1"
}

variable "persona_tokens_zip" {
  description = "Zip of the Persona token Lambda. Build it first: mise run //backend/tooling/persona-tokens:build."
  type        = string
  default     = "../../../backend/tooling/persona-tokens/dist/persona-tokens.zip"

  validation {
    condition     = fileexists(var.persona_tokens_zip)
    error_message = "persona_tokens_zip doesn't exist; build it first: mise run //backend/tooling/persona-tokens:build."
  }
}
