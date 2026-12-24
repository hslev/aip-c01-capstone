locals {
  # Every resource this project creates is named <project>-<env>-...
  name_prefix = "${var.project}-${var.environment}"

  # Cognito wants at least one callback URL. Until the site exists it points at
  # the reserved .invalid domain, which never resolves.
  web_origins = length(var.web_origins) > 0 ? var.web_origins : ["https://no-site-yet.invalid"]
  # Cognito compares callback URLs exactly; the web app always uses the root.
  web_urls = [for origin in local.web_origins : "${origin}/"]

  client_read_attributes = ["name", "email", "email_verified", "custom:region"]
  # What a signed-in user may change on themselves. Always explicit: left out,
  # Cognito picks its own default.
  client_write_attributes = ["name"]
}
