# agent-gateway

An AgentCore Gateway that gives an agent its tools, and a Cedar policy engine that denies every call unless a policy names the caller's role and the tool. Hides the Gateway, its role, the engine, a target for each tool's Lambda, and the text of the policies. Callers sign with IAM, and also need `bedrock-agentcore:InvokeGateway` on `gateway_arn`.

Which tools a caller sees in `tools/list` is no protection: AWS filters it on a best-effort basis. Cedar decides each call.

<!-- BEGIN_TF_DOCS -->
## Modules

No modules.

## Resources

| Name | Type |
| ---- | ---- |
| [aws_bedrockagentcore_gateway.this](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/bedrockagentcore_gateway) | resource |
| [aws_bedrockagentcore_gateway_target.this](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/bedrockagentcore_gateway_target) | resource |
| [aws_bedrockagentcore_policy.this](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/bedrockagentcore_policy) | resource |
| [aws_bedrockagentcore_policy_engine.this](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/bedrockagentcore_policy_engine) | resource |
| [aws_iam_role.this](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/iam_role) | resource |
| [aws_iam_role_policy.gateway](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/iam_role_policy) | resource |
| [aws_iam_policy_document.assume](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/data-sources/iam_policy_document) | data source |
| [aws_iam_policy_document.gateway](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/data-sources/iam_policy_document) | data source |

## Inputs

| Name | Description | Type | Default | Required |
| ---- | ----------- | ---- | ------- | :------: |
| aws_account_id | Account of the Gateway and of the roles that call it. | `string` | n/a | yes |
| name | Name of the Gateway; its role is <name>-gateway. Start with <project>-<env>- (the apply role manages only that pattern). | `string` | n/a | yes |
| region | Region of the Gateway. | `string` | n/a | yes |
| tools | Each tool, by the name a caller uses, with the function that does it. The function gets the input as its event. AgentCore's schemas know no enums, so the function checks what it is given. A tool listed here is closed until `callers` opens it. | <pre>map(object({<br/>    description  = string<br/>    function_arn = string<br/>    input = map(object({<br/>      description = string<br/>      type        = optional(string, "string")<br/>      required    = optional(bool, true)<br/>    }))<br/>  }))</pre> | n/a | yes |
| callers | Who may call which tools; everyone else, and every other tool, is denied. The key names the policy. `role_name` is an IAM role of this account, without a path. | <pre>map(object({<br/>    role_name = string<br/>    tools     = set(string)<br/>  }))</pre> | `{}` | no |

## Outputs

| Name | Description |
| ---- | ----------- |
| gateway_arn | ARN of the Gateway, for its callers' bedrock-agentcore:InvokeGateway. |
| gateway_name | Name of the Gateway; its id adds ten characters. |
| gateway_url | Address that MCP requests are posted to. |
| permits | Every Cedar policy, by name; whatever they don't permit is denied. |
| policy_engine_name | Name of the policy engine; its id adds ten characters. |
| role_name | Name of the Gateway's own role. |
| tool_names | What callers have to call each tool. |
<!-- END_TF_DOCS -->
