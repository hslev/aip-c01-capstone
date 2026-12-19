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

variable "github" {
  description = "Repo CI runs in. The OIDC sub uses the IDs: this repo gets GitHub's immutable ID-based format (#26)."
  type = object({
    owner    = optional(string, "hslev")
    owner_id = optional(number, 314636875)
    repo     = optional(string, "aip-c01-capstone")
    repo_id  = optional(number, 1499851060)
  })
  default = {}
}

variable "sso_permission_set_name" {
  description = "IAM Identity Center permission set the account owner applies with; its AWSReservedSSO_<name>_* role keeps state bucket access."
  type        = string
  # No default on purpose: a wrong name locks the owner out of state (the
  # root user still gets in).

  validation {
    condition     = can(regex("^[A-Za-z0-9+=,.@-]{1,32}$", var.sso_permission_set_name))
    error_message = "sso_permission_set_name must be a permission set name (1-32 chars, no wildcards)."
  }
}

variable "budget_alert_email" {
  description = "Where budget, anomaly and kill-switch alerts are emailed (the account owner)."
  type        = string
  # Personal, and CI plan output is public (#61).
  sensitive = true

  validation {
    condition     = can(regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$", var.budget_alert_email))
    error_message = "budget_alert_email must be an email address."
  }
}

variable "anomaly_monitor_arn" {
  description = "The account's per-service Cost Anomaly Detection monitor, which AWS creates (Default-Services-Monitor); the owner's subscription attaches to it. Find it: aws ce get-anomaly-monitors."
  type        = string

  validation {
    condition     = can(regex("^arn:aws:ce::[0-9]{12}:anomalymonitor/[0-9a-f-]+$", var.anomaly_monitor_arn))
    error_message = "anomaly_monitor_arn must be an anomaly monitor ARN (arn:aws:ce::<account>:anomalymonitor/<id>)."
  }

  validation {
    condition     = try(split(":", var.anomaly_monitor_arn)[4], "") == var.aws_account_id
    error_message = "anomaly_monitor_arn must be a monitor in aws_account_id, the account this stack applies to."
  }
}

variable "cost_guard_zip" {
  description = "cost-guard Lambda zip, relative to this stack. Build it first: mise run //backend/tooling/cost-guard:build."
  type        = string
  default     = "../../../backend/tooling/cost-guard/dist/cost-guard.zip"

  validation {
    condition     = fileexists(var.cost_guard_zip)
    error_message = "cost_guard_zip doesn't exist; build it first: mise run //backend/tooling/cost-guard:build."
  }
}
