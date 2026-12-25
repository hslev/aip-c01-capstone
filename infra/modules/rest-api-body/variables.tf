variable "document" {
  description = "The API's OpenAPI document as text (backend/shared/contracts/openapi/)."
  type        = string
}

variable "function_arn" {
  description = "Lambda that answers every route."
  type        = string
}

variable "user_pool_arn" {
  description = "Cognito user pool whose ID tokens the authorizer accepts."
  type        = string
}

variable "region" {
  description = "AWS region of the API and the function."
  type        = string
}

variable "integration_timeout_ms" {
  description = "How long API Gateway waits for the function. Keep the function's own timeout below it."
  type        = number
  default     = 29000
}
