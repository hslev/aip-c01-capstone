variable "name" {
  description = "Function name; also its role name and log group (/aws/lambda/<name>). Start with <project>-<env>- (the apply role manages only that pattern)."
  type        = string

  validation {
    condition     = can(regex("^[A-Za-z0-9_-]{1,64}$", var.name))
    error_message = "name must be a valid Lambda function name (1-64 letters, digits, - or _)."
  }
}

variable "artifact" {
  description = "The zip from the package's mise `build` task (dist/<package>.zip) and its filebase64sha256. Packaging is not this module's job (#37)."
  type = object({
    filename         = string
    source_code_hash = string
  })

  validation {
    condition     = endswith(var.artifact.filename, ".zip")
    error_message = "artifact.filename must be the built .zip."
  }
}

variable "handler" {
  description = "<module>.<attr> of a handler the package declares under [project.entry-points.\"capstone.lambda\"]."
  type        = string
}

variable "environment_variables" {
  description = "Non-secret settings for the function."
  type        = map(string)
  default     = {}
}

variable "policy_json" {
  description = "The function's own rights (an aws_iam_policy_document's json). Log writing is added by the module."
  type        = string
}

variable "settings" {
  description = "Sizing. Log retention is fixed at 30 days."
  type = object({
    timeout     = optional(number, 30)
    memory_size = optional(number, 256)
  })
  default = {}

  validation {
    condition     = var.settings.timeout >= 1 && var.settings.timeout <= 900
    error_message = "settings.timeout must be 1-900 seconds."
  }
}

variable "tracing" {
  description = "Trace every invocation with OpenTelemetry (AWS's layer, X-Ray write rights). Only cost-guard opts out: the kill switch must not depend on a layer."
  type        = bool
  default     = true
}

variable "assumable_by" {
  description = "ARNs of the IAM roles, or patterns of them, that may assume the function's role besides Lambda: evals run a checkout's code with it. Only for a role that can't reach a Claim."
  type        = list(string)
  default     = []

  validation {
    condition     = alltrue([for arn in var.assumable_by : can(regex("^arn:aws:iam::[0-9]{12}:role/[^*]", arn))])
    error_message = "assumable_by takes role ARNs that name the account and don't start with a wildcard."
  }
}
