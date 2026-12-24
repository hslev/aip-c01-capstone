variable "project" {
  description = "Project name, the first segment of the parameter path."
  type        = string
}

variable "environment" {
  description = "Deployment environment, the second segment of the parameter path."
  type        = string
}
