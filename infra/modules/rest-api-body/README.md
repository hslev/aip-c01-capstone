# rest-api-body

Renders an API's OpenAPI document (`backend/shared/contracts/openapi/`) as the `body` of an API Gateway REST API: the same routes, each behind the Cognito authorizer and sent to one Lambda, plus the gateway's own errors as RFC 9457 problem details. It creates nothing and needs no provider, so the API's integration test imports the very body that gets deployed.

<!-- BEGIN_TF_DOCS -->
## Modules

No modules.

## Resources

No resources.

## Inputs

| Name | Description | Type | Default | Required |
| ---- | ----------- | ---- | ------- | :------: |
| document | The API's OpenAPI document as text (backend/shared/contracts/openapi/). | `string` | n/a | yes |
| function_arn | Lambda that answers every route. | `string` | n/a | yes |
| region | AWS region of the API and the function. | `string` | n/a | yes |
| user_pool_arn | Cognito user pool whose ID tokens the authorizer accepts. | `string` | n/a | yes |
| integration_timeout_ms | How long API Gateway waits for the function. Keep the function's own timeout below it. | `number` | `29000` | no |

## Outputs

| Name | Description |
| ---- | ----------- |
| json | The `body` of an aws_api_gateway_rest_api. |
<!-- END_TF_DOCS -->
