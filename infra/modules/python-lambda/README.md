# python-lambda

A Python Lambda from a prebuilt zip: its own execution role (the caller's scoped policy plus log writing), its own `/aws/lambda/<name>` log group kept 30 days, python3.14 on arm64. The zip comes from the package's `mise run build` (`dist/<package>.zip`); packaging is not this module's job.

<!-- BEGIN_TF_DOCS -->
## Modules

No modules.

## Resources

| Name | Type |
| ---- | ---- |
| [aws_cloudwatch_log_group.this](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/cloudwatch_log_group) | resource |
| [aws_iam_role.this](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/iam_role) | resource |
| [aws_iam_role_policy.function](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/iam_role_policy) | resource |
| [aws_iam_role_policy.logs](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/iam_role_policy) | resource |
| [aws_iam_role_policy.tracing](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/iam_role_policy) | resource |
| [aws_lambda_function.this](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/lambda_function) | resource |
| [aws_iam_policy_document.assume](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/data-sources/iam_policy_document) | data source |
| [aws_iam_policy_document.logs](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/data-sources/iam_policy_document) | data source |
| [aws_iam_policy_document.tracing](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/data-sources/iam_policy_document) | data source |

## Inputs

| Name | Description | Type | Default | Required |
| ---- | ----------- | ---- | ------- | :------: |
| artifact | The zip from the package's mise `build` task (dist/<package>.zip) and its filebase64sha256. Packaging is not this module's job (#37). | <pre>object({<br/>    filename         = string<br/>    source_code_hash = string<br/>  })</pre> | n/a | yes |
| handler | <module>.<attr> of a handler the package declares under [project.entry-points."capstone.lambda"]. | `string` | n/a | yes |
| name | Function name; also its role name and log group (/aws/lambda/<name>). Start with <project>-<env>- (the apply role manages only that pattern). | `string` | n/a | yes |
| policy_json | The function's own rights (an aws_iam_policy_document's json). Log writing is added by the module. | `string` | n/a | yes |
| assumable_by | ARNs of the IAM roles, or patterns of them, that may assume the function's role besides Lambda: evals run a checkout's code with it. Only for a role that can't reach a Claim. | `list(string)` | `[]` | no |
| environment_variables | Non-secret settings for the function. | `map(string)` | `{}` | no |
| settings | Sizing. Log retention is fixed at 30 days. | <pre>object({<br/>    timeout     = optional(number, 30)<br/>    memory_size = optional(number, 256)<br/>  })</pre> | `{}` | no |
| tracing | Trace every invocation with OpenTelemetry (AWS's layer, X-Ray write rights). Only cost-guard opts out: the kill switch must not depend on a layer. | `bool` | `true` | no |

## Outputs

| Name | Description |
| ---- | ----------- |
| architectures | Instruction set architectures. |
| assumable_by | Who else may assume the function's role; empty for nearly every function. |
| environment_variables | Environment the function runs with. |
| function_arn | Lambda function ARN (unqualified). |
| function_name | Lambda function name. |
| handler | Handler the function runs. |
| layers | Layers the function runs with: the OpenTelemetry layer, or none. |
| role_arn | Execution role ARN. |
| role_name | Execution role name. |
| runtime | Lambda runtime. |
| source_code_hash | Hash of the deployed zip. |
| tracing_mode | X-Ray mode: Active when traced. |
<!-- END_TF_DOCS -->
