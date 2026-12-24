# bootstrap-contract

What the `bootstrap` stack publishes for other stacks, read from its SSM parameters under `/<project>/<env>/bootstrap/`. Data only: it creates nothing. The producer is `stacks/bootstrap/contract.tf`; add a value there and in `keys.json`. Only `foundation` reads it, and passes on what the contexts need.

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
| ops_alarm_topic_arn | Topic that emails the operator. Never the budget-alarm topic, which fires the kill switch. |
<!-- END_TF_DOCS -->
