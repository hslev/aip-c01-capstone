provider "aws" {
  region              = var.region
  allowed_account_ids = [var.aws_account_id]

  default_tags {
    tags = {
      Project        = var.project
      Environment    = var.environment
      BoundedContext = "platform"
      Stack          = "bootstrap"
      ManagedBy      = "opentofu"
    }
  }
}
