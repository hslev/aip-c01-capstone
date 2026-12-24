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
  # us-east-1 for everything: cheapest, and every AgentCore feature is there.
  default = "us-east-1"
}
