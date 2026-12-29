module "foundation" {
  source = "../../modules/foundation-contract"

  project     = var.project
  environment = var.environment
}
