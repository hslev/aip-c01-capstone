provider "aws" {
  region              = var.region
  allowed_account_ids = [var.aws_account_id]

  default_tags {
    tags = {
      Project        = var.project
      Environment    = var.environment
      BoundedContext = "platform"
      Stack          = "foundation"
      ManagedBy      = "opentofu"
      # The repo release (#75): changes once per release, never per merge.
      Version = trimspace(file("${path.root}/../../../VERSION"))
    }
  }
}
