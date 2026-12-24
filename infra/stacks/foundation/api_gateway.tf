# API Gateway has one logging role per account and region, shared by every API in
# it, so it belongs to no context. Without it no stage can write access logs.

data "aws_iam_policy_document" "api_gateway_assume" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["apigateway.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "api_gateway_logs" {
  name               = "${local.name_prefix}-api-gateway-logs"
  description        = "Lets API Gateway write access logs to CloudWatch"
  assume_role_policy = data.aws_iam_policy_document.api_gateway_assume.json
}

# The rights of AWS's own AmazonAPIGatewayPushToCloudWatchLogs, which is the only set its
# documentation names. API Gateway checks the role for them when it is set. `*`, because
# the role serves every API of the account, and it also makes log groups of its own.
data "aws_iam_policy_document" "api_gateway_logs" {
  statement {
    sid    = "WriteAccessLogs"
    effect = "Allow"
    actions = [
      "logs:CreateLogGroup",
      "logs:CreateLogStream",
      "logs:DescribeLogGroups",
      "logs:DescribeLogStreams",
      "logs:FilterLogEvents",
      "logs:GetLogEvents",
      "logs:PutLogEvents",
    ]
    resources = ["*"]
  }
}

resource "aws_iam_role_policy" "api_gateway_logs" {
  name   = "write-access-logs"
  role   = aws_iam_role.api_gateway_logs.name
  policy = data.aws_iam_policy_document.api_gateway_logs.json
}

resource "aws_api_gateway_account" "this" {
  cloudwatch_role_arn = aws_iam_role.api_gateway_logs.arn

  depends_on = [aws_iam_role_policy.api_gateway_logs]
}
