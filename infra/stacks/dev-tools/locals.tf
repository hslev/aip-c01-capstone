locals {
  # Every resource this project creates is named <project>-<env>-...
  name_prefix = "${var.project}-${var.environment}-dev-tools"

  user_pool_arn = "arn:aws:cognito-idp:${var.region}:${var.aws_account_id}:userpool/${module.foundation.user_pool_id}"

  # The web app's own list, so there is no second one. `//infra:users:personas` makes a
  # user <username_prefix><id> for each of these and keeps its password in
  # <password_prefix>/<id>/password. Its own test pins both prefixes.
  persona_ids     = jsondecode(file("${path.module}/../../../frontend/web/src/shared/persona/personas.json"))[*].id
  username_prefix = "persona-"
  password_prefix = "/${var.project}/${var.environment}/personas"
}
