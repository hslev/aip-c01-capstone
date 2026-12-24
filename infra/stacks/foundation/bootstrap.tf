module "bootstrap" {
  source = "../../modules/bootstrap-contract"

  project     = var.project
  environment = var.environment
}
