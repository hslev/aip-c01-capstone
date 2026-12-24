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

# AWS's own policy for this: API Gateway checks the role for these rights on every
# log group when it is set.
resource "aws_iam_role_policy_attachment" "api_gateway_logs" {
  role       = aws_iam_role.api_gateway_logs.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonAPIGatewayPushToCloudWatchLogs"
}

resource "aws_api_gateway_account" "this" {
  cloudwatch_role_arn = aws_iam_role.api_gateway_logs.arn

  depends_on = [aws_iam_role_policy_attachment.api_gateway_logs]
}
