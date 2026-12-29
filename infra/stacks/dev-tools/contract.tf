# The stack's published interface. The web stack reads these parameters through
# modules/dev-tools-contract, never this stack's state or resources.

resource "aws_ssm_parameter" "contract" {
  for_each = {
    api-domain = "${aws_api_gateway_rest_api.dev_tools.id}.execute-api.${var.region}.amazonaws.com"
    api-stage  = aws_api_gateway_stage.dev_tools.stage_name
  }

  name = "/${var.project}/${var.environment}/dev-tools/${each.key}"
  type = "String"
  # insecure_value: not a secret, so plans show it.
  insecure_value = each.value
}
