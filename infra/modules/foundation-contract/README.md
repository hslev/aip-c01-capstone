# foundation-contract

What the `foundation` stack publishes for other stacks, read from its SSM parameters under `/<project>/<env>/foundation/`. Data only: it creates nothing. The producer is `stacks/foundation/contract.tf`; add a value there and in `keys.json`. None is a secret; the web app shows the browser all of them but the alarm topic.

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
| auth_domain | Host of Cognito managed login, without a scheme. |
| issuer | Issuer (`iss`) of the pool's tokens. |
| machine_client_id | App client of evals and `cloud` tests (admin password flow only). |
| ops_alarm_topic_arn | Topic a stack's alarms notify; it emails the operator. |
| user_pool_id | Cognito user pool that holds staff users. |
| web_client_id | App client of the web app (managed login, code flow). |
<!-- END_TF_DOCS -->
