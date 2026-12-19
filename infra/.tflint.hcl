# One tflint config for every stack and module (#35, #37). Plugin versions are
# pinned here; `mise run //infra:lint` installs them with `tflint --init`.

config {
  call_module_type = "local"
}

plugin "terraform" {
  enabled = true
  preset  = "recommended"
}

# Not in `recommended`; infra/CODING_STANDARDS.md `snake-case-singular` requires snake_case names.
rule "terraform_naming_convention" {
  enabled = true
}

plugin "aws" {
  enabled = true
  version = "0.50.0"
  source  = "github.com/terraform-linters/tflint-ruleset-aws"
}

# Direction rules in Rego; policies live in infra/policies (TFLINT_OPA_POLICY_DIR).
plugin "opa" {
  enabled = true
  version = "0.12.0"
  source  = "github.com/terraform-linters/tflint-ruleset-opa"
}
