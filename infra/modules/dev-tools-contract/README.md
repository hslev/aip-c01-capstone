# dev-tools-contract

What the `dev-tools` stack publishes for the `web` stack, the only one that may read it, from its SSM parameters under `/<project>/<env>/dev-tools/`. Data only: it creates nothing. The producer is `stacks/dev-tools/contract.tf`; add a value there and in `keys.json`. Every value is public. The stack exists only in `dev`, so nothing publishes these parameters anywhere else.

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
| api_domain | Host of the dev tools' API, without a scheme. |
| api_stage | The API's stage: the first segment of every path, `/<stage>/persona-token`. |
<!-- END_TF_DOCS -->
