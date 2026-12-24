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

variable "web_origins" {
  description = "Origins Cognito may send a signed-in user back to: the deployed site's URL without a trailing slash. Empty until the web stack exists, and then nobody can sign in through the browser yet (envs/<env>.tfvars)."
  type        = list(string)
  default     = []

  validation {
    condition     = alltrue([for origin in var.web_origins : can(regex("^https://[a-z0-9.-]+$", origin))])
    error_message = "Each web origin must be https://<host>, with no path or trailing slash."
  }
}
