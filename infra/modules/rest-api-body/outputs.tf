output "json" {
  description = "The `body` of an aws_api_gateway_rest_api."
  value       = jsonencode(local.body)
}
