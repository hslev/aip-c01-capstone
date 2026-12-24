# The stack's published interface. The foundation stack reads it through
# modules/bootstrap-contract, never this stack's state or resources.

resource "aws_ssm_parameter" "contract" {
  for_each = {
    ops-alarm-topic-arn = aws_sns_topic.ops_alarm.arn
  }

  name = "/${var.project}/${var.environment}/bootstrap/${each.key}"
  type = "String"
  # insecure_value: not a secret, so plans show it.
  insecure_value = each.value
}
