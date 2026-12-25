# The stack's published interface. The web stack reads these parameters through
# modules/claims-handling-contract, never this stack's state or resources.

resource "aws_ssm_parameter" "contract" {
  for_each = {
    api-domain    = "${aws_api_gateway_rest_api.claims.id}.execute-api.${var.region}.amazonaws.com"
    api-stage     = aws_api_gateway_stage.claims.stage_name
    socket-domain = "${aws_apigatewayv2_api.live.id}.execute-api.${var.region}.amazonaws.com"
    socket-stage  = aws_apigatewayv2_stage.live.name
    # Where the browser sends an upload. Must be the address the API signs grants for.
    upload-origin = "https://${aws_s3_bucket.intake.bucket}.s3.${var.region}.amazonaws.com"
  }

  name = "/${var.project}/${var.environment}/claims-handling/${each.key}"
  type = "String"
  # insecure_value: not a secret, so plans show it.
  insecure_value = each.value
}
