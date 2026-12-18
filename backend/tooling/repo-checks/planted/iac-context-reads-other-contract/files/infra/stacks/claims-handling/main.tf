terraform {
  required_version = "~> 1.13"
}

module "portfolio" {
  source = "../../modules/portfolio-analytics-contract"
}
