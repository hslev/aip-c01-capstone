module "claims_handling" {
  source = "../../modules/claims-handling-contract"

  project     = var.project
  environment = var.environment
}
