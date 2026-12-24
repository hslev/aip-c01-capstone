# keys.json, not a list here: scripts/missing-contracts.sh reads it too.
data "aws_ssm_parameter" "contract" {
  for_each = toset(jsondecode(file("${path.module}/keys.json")))

  name = "/${var.project}/${var.environment}/claims-handling/${each.key}"
}
