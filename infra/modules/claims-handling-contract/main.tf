data "aws_ssm_parameter" "contract" {
  for_each = toset(["api-domain", "api-stage", "upload-origin"])

  name = "/${var.project}/${var.environment}/claims-handling/${each.key}"
}
