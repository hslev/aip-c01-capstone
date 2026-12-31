variable "project" {
  description = "Project name; prefixes resource names and fills the Project tag."
  type        = string
  default     = "aip-c01-capstone"
}

variable "environment" {
  description = "Deployment environment, set from MISE_ENV through TF_VAR_environment."
  type        = string

  validation {
    condition     = contains(["dev"], var.environment)
    error_message = "Only the dev environment exists so far."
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

variable "sso_permission_set_name" {
  description = "IAM Identity Center permission set of the account owner; its AWSReservedSSO_<name>_* role may run evals as the agent and as the Policy search."
  type        = string

  validation {
    condition     = can(regex("^[A-Za-z0-9+=,.@-]{1,32}$", var.sso_permission_set_name))
    error_message = "sso_permission_set_name must be a permission set name (1-32 chars, no wildcards)."
  }
}

variable "page_limit" {
  description = "Most pages a Proof of Loss may have before the pipeline refuses to pay for reading it."
  type        = number
  default     = 5

  validation {
    condition     = var.page_limit >= 1 && var.page_limit <= 20
    error_message = "page_limit must be 1-20."
  }
}

variable "pipeline_zip" {
  description = "Zip of the task Lambdas (the migrator and the pipeline steps). Build it first: mise run //backend/claims-handling/pipeline:build."
  type        = string
  default     = "../../../backend/claims-handling/pipeline/dist/claims-handling-pipeline.zip"

  validation {
    condition     = fileexists(var.pipeline_zip)
    error_message = "pipeline_zip doesn't exist; build it first: mise run //backend/claims-handling/pipeline:build."
  }
}

variable "live_zip" {
  description = "Zip of the WebSocket's Lambdas. Build it first: mise run //backend/claims-handling/live:build."
  type        = string
  default     = "../../../backend/claims-handling/live/dist/claims-handling-live.zip"

  validation {
    condition     = fileexists(var.live_zip)
    error_message = "live_zip doesn't exist; build it first: mise run //backend/claims-handling/live:build."
  }
}

variable "api_zip" {
  description = "Zip of the API Lambda. Build it first: mise run //backend/claims-handling/api:build."
  type        = string
  default     = "../../../backend/claims-handling/api/dist/claims-handling-api.zip"

  validation {
    condition     = fileexists(var.api_zip)
    error_message = "api_zip doesn't exist; build it first: mise run //backend/claims-handling/api:build."
  }
}
