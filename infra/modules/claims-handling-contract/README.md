# claims-handling-contract

What the `claims-handling` stack publishes for the `web` stack, the only one that may read it, from its SSM parameters under `/<project>/<env>/claims-handling/`. Data only: it creates nothing. The producer is `stacks/claims-handling/contract.tf`; add a value there and in `keys.json`. Every value is public.

<!-- BEGIN_TF_DOCS -->
## Modules

No modules.

## Resources

| Name | Type |
| ---- | ---- |
| [aws_ssm_parameter.contract](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/data-sources/ssm_parameter) | data source |

## Inputs

| Name | Description | Type | Default | Required |
| ---- | ----------- | ---- | ------- | :------: |
| environment | Deployment environment, the second segment of the parameter path. | `string` | n/a | yes |
| project | Project name, the first segment of the parameter path. | `string` | n/a | yes |

## Outputs

| Name | Description |
| ---- | ----------- |
| api_domain | Host of the Claims Handling API, without a scheme. |
| api_stage | The API's stage: the first segment of every path, `/<stage>/claims`. |
| socket_domain | Host of the WebSocket API for live updates, without a scheme. |
| socket_stage | The WebSocket API's stage, and its whole path: `/<stage>`. |
| upload_origin | Origin the browser uploads documents to, for the page's connect-src. |
<!-- END_TF_DOCS -->
