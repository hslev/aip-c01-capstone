# The dev tools exist only in dev, so nothing publishes these parameters anywhere else
# and this stack can't be planned there. When prod is created, don't deploy dev-tools to
# it: that stack refuses. Instead give this module, its origin and its behaviour in
# cdn.tf, and devToolsUrl in locals.tf an "only in dev" switch, and leave dev-tools out
# of prod's deploy (scripts/deploy.sh). See docs/adr/0008-dev-only-infrastructure-in-one-stack.md.
module "dev_tools" {
  source = "../../modules/dev-tools-contract"

  project     = var.project
  environment = var.environment
}
