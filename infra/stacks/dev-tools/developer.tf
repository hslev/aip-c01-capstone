# Who may become a Persona. A group of foundation's pool, but it lives here because it
# must not exist in prod; foundation has only the staff roles. No API gives it any
# right: a developer has no staff role, and gets one only by becoming a Persona.
resource "aws_cognito_user_group" "developer" {
  name         = "developer"
  description  = "Signs in as a Persona through the Dev Panel. Only in dev."
  user_pool_id = module.foundation.user_pool_id
}
