variable "name" {
  description = "Name of the Gateway; its role is <name>-gateway. Start with <project>-<env>- (the apply role manages only that pattern)."
  type        = string

  validation {
    condition     = can(regex("^[a-z](-?[a-z0-9])*$", var.name)) && length(var.name) <= 48
    error_message = "name must be at most 48 lower-case letters, digits and single hyphens, and start with a letter."
  }
}

variable "aws_account_id" {
  description = "Account of the Gateway and of the roles that call it."
  type        = string
}

variable "region" {
  description = "Region of the Gateway."
  type        = string
}

variable "tools" {
  description = "Each tool, by the name a caller uses, with the function that does it. The function gets the input as its event. AgentCore's schemas know no enums, so the function checks what it is given. A tool listed here is closed until `callers` opens it."
  type = map(object({
    description  = string
    function_arn = string
    input = map(object({
      description = string
      type        = optional(string, "string")
      required    = optional(bool, true)
    }))
  }))

  validation {
    condition     = alltrue([for name in keys(var.tools) : can(regex("^[a-z][a-z0-9]*(_[a-z0-9]+)*$", name))])
    error_message = "A tool's name must be snake_case."
  }
}

variable "callers" {
  description = "Who may call which tools; everyone else, and every other tool, is denied. The key names the policy. `role_name` is an IAM role of this account, without a path."
  type = map(object({
    role_name = string
    tools     = set(string)
  }))
  default = {}

  validation {
    condition     = alltrue([for caller in values(var.callers) : length(setsubtract(caller.tools, keys(var.tools))) == 0])
    error_message = "A caller can be given only tools that are in `tools`."
  }

  validation {
    condition     = alltrue(flatten([for key, caller in var.callers : [for tool in caller.tools : can(regex("^[a-z][a-z0-9_]{0,47}$", "${key}_${tool}"))]]))
    error_message = "<caller>_<tool> names a policy: at most 48 lower-case letters, digits and underscores."
  }
}
