terraform {
  required_version = "~> 1.13"
}

module "claims" {
  source = "../../modules/claims-handling-contract"
}
