terraform {
  required_version = "~> 1.13"
}

module "dev_tools" {
  source = "../../modules/dev-tools-contract"
}
