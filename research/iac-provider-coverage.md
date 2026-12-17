# Terraform / OpenTofu provider coverage for the service set

Research for [#10](https://github.com/hslev/aws-learning-journey/issues/10) (child of map [#1](https://github.com/hslev/aws-learning-journey/issues/1)). The service set comes from [#7](https://github.com/hslev/aws-learning-journey/issues/7).
Researched 2026-12-17. Sources: the `hashicorp/aws` and `hashicorp/awscc` CHANGELOGs and resource docs on GitHub (the same files the Terraform Registry renders), the awscc generator config, the AWS docs, and the OpenTofu changelogs and registry API.

**Latest releases on 2026-12-17:**

| Component | Version | Date |
|---|---|---|
| `hashicorp/aws` | **6.75.0** | 2026-12-03 |
| `hashicorp/awscc` | **1.112.0** | 2026-12-03 |
| Terraform | 1.17.3 | 2026-12-02 |
| OpenTofu | 1.13.12 | 2026-12-17 (1.14.0 is unreleased) |

"Earliest version" means the first provider release that has the resource, or the specific argument the design needs. It comes from the `**New Resource:**` or enhancement line in the CHANGELOG. Several of these were also checked against the resource doc at that tag.

## TL;DR

- **`hashicorp/aws` alone covers almost all of it.** Every service in #7 has a native `aws_*` resource. The only missing resource type is **Prompt Management prompt versions**, which `awscc_bedrock_prompt_version` covers (awscc ≥ 1.7.0).
- **Minimum version: `hashicorp/aws` ≥ 6.72.0.** That release (2026-11-04) added the Bedrock Data Automation resources. The AgentCore Web Search connector target needs ≥ 6.63.0. **Pin `~> 6.75`.** The AgentCore resources still get a fix or new argument almost every week.
- **One real gap:** you can't create a Bedrock KB on Aurora until its pgvector schema exists (extension, table, HNSW and GIN indexes), and the AWS provider can't run SQL. Workaround: `terraform_data` + `aws rds-data execute-statement` through the Data API. About **2 h**.
- **Things that need no IaC at all:** Cohere rerank, hybrid search and metadata filters are set per `Retrieve` request. System-defined cross-region inference profiles already exist, and you only read them with a data source.
- **awscc can't replace aws for AgentCore.** awscc deliberately doesn't generate `AWS::BedrockAgentCore::GatewayTarget` (it overflows the stack, see [awscc #2817](https://github.com/hashicorp/terraform-provider-awscc/issues/2817)), so Gateway targets, including Lambda MCP targets and Web Search, need `hashicorp/aws`.
- **Workaround total: about 3 h for provider gaps, plus about 2.5 h of one-off operational steps; about 5.5 h altogether.**
- **OpenTofu works for this project.** Both providers are MPL-2.0 and appear on `registry.opentofu.org` the same day they're released (6.75.0 and 1.112.0 are both listed). OpenTofu adds client-side state encryption. It doesn't support Terraform 1.14's `list` resources/`query` or `action` blocks, but this project needs neither.

## Coverage table

**P** = provider, **a** = `hashicorp/aws`, **cc** = `hashicorp/awscc`. Every row is supported in us-east-1.

### Bedrock AgentCore

| Item | P | Resource type(s) | Earliest | Notes |
|---|---|---|---|---|
| Runtime | a | `aws_bedrockagentcore_agent_runtime`, `aws_bedrockagentcore_agent_runtime_endpoint` | 6.17.0 (2025-10-16) | Direct code deploy from S3 (`agent_runtime_artifact.code_configuration`) needs 6.22.0, so you don't need a Docker/ECR build. `custom_jwt_authorizer.custom_claim` (Cognito group claims) needs 6.38.0. Also in awscc: `awscc_bedrockagentcore_runtime` (1.57.0). |
| Gateway | a | `aws_bedrockagentcore_gateway` | 6.17.0 | Attaching a Policy engine (`policy_engine_configuration`) needs 6.50.0. Also in awscc as `awscc_bedrockagentcore_gateway` (1.58.0). |
| Gateway Lambda MCP targets | a | `aws_bedrockagentcore_gateway_target` (`target_configuration.mcp.lambda`) | 6.17.0 | The Lambda target was in the first release (verified in the v6.17.0 doc). **awscc doesn't have this resource**: its generation is suppressed in `all_schemas.hcl`. |
| Policy (Cedar) | a | `aws_bedrockagentcore_policy_engine` (6.47.0), `aws_bedrockagentcore_policy` (6.50.0) + gateway `policy_engine_configuration` (6.50.0) | 6.50.0 | Also in awscc: `awscc_bedrockagentcore_policy` (1.74.0) and `_policy_engine`. |
| Identity | a | `aws_bedrockagentcore_workload_identity`, `aws_bedrockagentcore_oauth2_credential_provider`, `aws_bedrockagentcore_token_vault_cmk` (6.18.0); `aws_bedrockagentcore_api_key_credential_provider` (6.17.0) | 6.18.0 | Also in awscc: `awscc_bedrockagentcore_workload_identity` (1.63.0). |
| Memory + strategies | a | `aws_bedrockagentcore_memory`, `aws_bedrockagentcore_memory_strategy` | 6.18.0 | `USER_PREFERENCE` is available from 6.18.0. **`EPISODIC` type needs 6.43.0**; episodic `reflection_configuration` needs 6.57.1; the bug fixes for running several strategies on one memory are in 6.58.0. awscc: `awscc_bedrockagentcore_memory` (1.59.0), with strategies inline. |
| Observability | a | Transaction Search: `aws_cloudwatch_log_resource_policy` + `aws_xray_trace_segment_destination` + `aws_xray_indexing_rule` (6.46.0). Memory and Gateway logs and traces: `aws_cloudwatch_log_delivery_source` / `_destination` / `aws_cloudwatch_log_delivery` (5.83.0; an X-Ray destination type needs 6.21.0) | 6.46.0 | AWS requires Transaction Search to be turned on once per account. Before 6.46.0 that took a CLI call. Runtime creates its own log group; Memory and Gateway need vended-log deliveries (`APPLICATION_LOGS`, `TRACES`) ([AgentCore observability docs](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/observability-configure.html)). ADOT in the agent code is app-side, not IaC. |
| Evaluations | a | `aws_bedrockagentcore_evaluator` (6.51.0), `aws_bedrockagentcore_online_evaluation_config` (6.47.0) | 6.51.0 | Also in awscc: `awscc_bedrockagentcore_evaluator` (1.74.0). |
| Web Search | a | `aws_bedrockagentcore_gateway_target` with `target_configuration.mcp.connector` (`connector_id = "web-search"`) | 6.63.0 (2026-09-03) | AWS ships Web Search as a managed Gateway connector ([docs](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway-target-connector-web-search-tool.html)). If you call the direct `InvokeWebSearch` API instead, there's nothing to provision beyond an IAM permission. |

### Bedrock

| Item | P | Resource type(s) | Earliest | Notes |
|---|---|---|---|---|
| Data Automation project | a | `aws_bedrockdataautomation_project` | **6.72.0** (2026-11-04) | Six weeks old. awscc has had `awscc_bedrock_data_automation_project` since 1.32.0, if aws gives trouble. |
| BDA custom blueprints | a | `aws_bedrockdataautomation_blueprint` | 6.72.0 | The `schema` is JSON (`jsonencode`/`file`). awscc: `awscc_bedrock_blueprint` (1.32.0). |
| KB on Aurora pgvector | a | `aws_bedrockagent_knowledge_base` (`storage_configuration.rds_configuration`) | 5.47.0 | `rds_configuration` was present at 5.47.0 (checked in the doc). `field_mapping.custom_metadata_field` (one JSONB column for metadata filters) needs 6.22.0. **Gap: the DB schema must exist first, see below.** |
| KB data source + hierarchical chunking | a | `aws_bedrockagent_data_source` (5.49.0); `hierarchical_chunking_configuration` | 5.66.0 | |
| Cohere Rerank config | none | none | n/a | Reranking (`rerankingConfiguration`) is set on each `Retrieve`/`RetrieveAndGenerate` call, not on the KB ([AWS docs](https://docs.aws.amazon.com/bedrock/latest/userguide/rerank-use.html)). The same goes for hybrid search (`overrideSearchType`) and metadata filters. The IaC only grants the KB role IAM access to the rerank model. |
| Guardrails incl. contextual grounding | a | `aws_bedrock_guardrail` (`contextual_grounding_policy_config`), `aws_bedrock_guardrail_version` | 5.63.0 / 5.70.0 | Contextual grounding was in the first release (checked in the v5.63.0 doc). |
| Prompt Management prompts | a | `aws_bedrockagent_prompt` | 5.98.0 | |
| **Prompt versions** | **cc** | **`awscc_bedrock_prompt_version`** | awscc 1.7.0 | **There's no `aws_*` resource for prompt versions.** Point the awscc version at the `aws_bedrockagent_prompt` ARN. |
| Model Invocation Logging | a | `aws_bedrock_model_invocation_logging_configuration` | 5.26.0 | One per region: define it in exactly one configuration. |
| Inference profiles | a | data sources `aws_bedrock_inference_profile(s)` (5.71.0); `aws_bedrock_inference_profile` (5.81.0) for application profiles | 5.71.0 | System-defined cross-region profiles (`us.anthropic…`) already exist, so you only read them. Create an application profile only if you want per-agent cost tags. Anthropic first-use access: `aws_bedrock_use_case_for_model_access` (6.53.0). |

### Data, identity, front door, glue

| Item | P | Resource type(s) | Earliest | Notes |
|---|---|---|---|---|
| Aurora PG Serverless v2, 0 ACU + auto-pause | a | `aws_rds_cluster` (`serverlessv2_scaling_configuration.min_capacity = 0`, `seconds_until_auto_pause`) + `aws_rds_cluster_instance` (`db.serverless`) | 5.81.0 | `min_capacity = 0` allowed from 5.80.0; `seconds_until_auto_pause` from 5.81.0. |
| Data API | a | `aws_rds_cluster.enable_http_endpoint` | 5.64.0 | This is the version that let you toggle it on Serverless v2. |
| Glue Iceberg table | a | `aws_glue_catalog_table` (`open_table_format_input.iceberg_input`) | 5.16.0 | A typed Iceberg schema/partition spec (`iceberg_table_input`) needs 6.36.0. `aws_glue_catalog_table_optimizer` (5.65.0) is the managed alternative to scheduled `OPTIMIZE`. |
| LF data cell filters (+ grants) | a | `aws_lakeformation_data_cells_filter`, `aws_lakeformation_permissions.data_cells_filter` | 5.41.0 | Also needs `aws_lakeformation_data_lake_settings` (make the Terraform role an LF admin) and `aws_lakeformation_resource` (register the S3 location). These have existed since 3.22.0. |
| Cognito groups | a | `aws_cognito_user_group` | < 3.0.0 | |
| Pre-token-generation V2 trigger | a | `aws_cognito_user_pool.lambda_config.pre_token_generation_config` (`lambda_version = "V2_0"`) | 5.41.0 | V2 needs `user_pool_tier = "ESSENTIALS"` or `PLUS`. `user_pool_tier` is available from 5.83.0. |
| Identity Pool role mapping | a | `aws_cognito_identity_pool` + `aws_cognito_identity_pool_roles_attachment` (`role_mapping`) | < 3.0.0 | |
| API Gateway REST response streaming | a | `aws_api_gateway_integration.response_transfer_mode = "STREAM"` | 6.25.0 (2025-12-04) | AWS launched the feature 2025-11-19. A 900 s timeout in STREAM mode needs 6.26.0. |
| Step Functions | a | `aws_sfn_state_machine` | < 3.0.0 | |
| EventBridge rules / S3 → EventBridge | a | `aws_cloudwatch_event_rule`/`_target`; `aws_s3_bucket_notification.eventbridge` (3.74.0) | < 3.0.0 | |
| EventBridge Scheduler | a | `aws_scheduler_schedule` (4.41.0), `aws_scheduler_schedule_group` (4.40.0) | 4.41.0 | Use the universal target `arn:aws:scheduler:::aws-sdk:athena:startQueryExecution` for `OPTIMIZE`. |
| AppConfig | a | `aws_appconfig_application`/`_environment`/`_configuration_profile`/`_hosted_configuration_version`/`_deployment_strategy` (3.50.0), `aws_appconfig_deployment` (3.51.0) | 3.51.0 | |
| Macie classification job | a | `aws_macie2_account` + `aws_macie2_classification_job` | 3.39.0 | `job_type = "ONE_TIME"`. Destroying the resource cancels the job; it doesn't undo the scan. |
| CloudWatch dashboard | a | `aws_cloudwatch_dashboard` | < 3.0.0 | |
| Athena workgroup (engine v3) | a | `aws_athena_workgroup` | < 3.0.0 | |

## Gaps and workarounds

| # | Gap | Why | Workaround | Hours |
|---|---|---|---|---|
| 1 | **Aurora pgvector schema for the KB** (and the Claims/Policy edge tables) | Bedrock requires the `vector` extension, a schema, a table, an HNSW index on the embedding and a GIN index on the text (plus a GIN index on `custom_metadata`) **before** `CreateKnowledgeBase`. These can't be changed afterwards ([AWS docs](https://docs.aws.amazon.com/bedrock/latest/userguide/knowledge-base-setup-rds.html)). The AWS provider has no SQL resource. | `terraform_data` + `local-exec` that runs an idempotent `.sql` file through `aws rds-data execute-statement`, retrying on `DatabaseResumingException` because the cluster pauses at 0 ACU. Use `triggers_replace` on the file hash and `depends_on` from the KB. The Data API avoids the VPC/NAT that the `cyrilgdn/postgresql` provider would need. | **2** |
| 2 | **Prompt Management versions** | There's no `aws_bedrockagent_prompt_version`. | Add `hashicorp/awscc` and use `awscc_bedrock_prompt_version`, pointed at the `aws_bedrockagent_prompt` ARN. The fallback is `terraform_data` + `aws bedrock-agent create-prompt-version`. | **1** |
| | **Provider gaps subtotal** | | | **3** |
| 3 | KB ingestion after documents are uploaded | `StartIngestionJob` is an action, not a resource. | `terraform_data` triggered on the data-source config hash, or a `make sync-kb` target. | 0.5 |
| 4 | Historical NFIP load (Athena CTAS) | A one-off data load. The Glue table exists in IaC, but its rows don't. | A script that runs `StartQueryExecution` once. | 1 |
| 5 | AgentCore Runtime artifact | The provider deploys an artifact but doesn't build one. | A build step that zips the Strands agent and uploads it to S3 (`code_configuration`); no Docker needed. | 1 |
| | **Operational subtotal** | | | **2.5** |
| | **Total** | | | **≈ 5.5 h** |

Not counted as gaps:
- Rerank, hybrid search and filters are request-time settings.
- System inference profiles already exist.
- Transaction Search has been native since aws 6.46.0.
- Web Search is native since 6.63.0.
- BDA is native since 6.72.0.

## Risks

- **AgentCore resources are young and change fast.** Recent CHANGELOGs include regressions and fixes:
  - `gateway_target` refresh panic in 6.48.0, fixed in 6.49.0.
  - `gateway` authorizer regression in 6.36.0, fixed in 6.37.0.
  - `memory_strategy` multi-strategy bugs fixed in 6.58.0.
  - `memory_strategy.namespaces` deprecated in 6.57.1.

  Pin `~> 6.75` and read the CHANGELOG before upgrading.
- **BDA support in the aws provider is six weeks old.** awscc has had it for much longer, so it's the fallback.
- **The awscc Cloud Control path has limits.** awscc only generates types that CloudFormation supports through Cloud Control, and it skips some, GatewayTarget among them. Use awscc only where aws has no resource (prompt versions). Mixing the two providers is fine because they share ARNs.

## OpenTofu vs Terraform

| Topic | Terraform 1.17.3 | OpenTofu 1.13.12 | Matters here? |
|---|---|---|---|
| Licence | BUSL-1.1 for 1.6.0 and later ([LICENSE](https://github.com/hashicorp/terraform/blob/main/LICENSE)) | MPL-2.0 | No, for personal or learning use. Both providers are MPL-2.0. |
| Provider availability | registry.terraform.io | registry.opentofu.org lists `hashicorp/aws` 6.75.0 and `hashicorp/awscc` 1.112.0 (checked through the registry API on 2026-12-17) | No. The same binaries and the same versions. OpenTofu 1.10 also maps `registry.terraform.io` lock-file entries to the OpenTofu registry. |
| Registry mirroring | `terraform providers mirror`, network mirrors | `tofu providers mirror`. 1.14 adds credential forwarding to download URLs. OpenTofu can also install from OCI registries. | No, for a single-developer repo. |
| State encryption | None client-side (rely on S3 SSE-KMS) | Built-in client-side state and plan encryption since 1.7 (AES-GCM; key providers pbkdf2, AWS KMS, …) | It's a nice extra. State holds the Aurora secret ARN and Cognito IDs, not secret values, if `manage_master_user_password` is used. |
| S3 backend locking | `use_lockfile` (no DynamoDB) | Same, since 1.10 | No. Both avoid the DynamoDB table. |
| Ephemeral resources / write-only attributes | Yes | Yes, since 1.11 | No. Neither is needed. |
| `list` resources / `terraform query`, `action` blocks (TF 1.14+) | Yes | **No**: open issues [#3787](https://github.com/opentofu/opentofu/issues/3787) and [#3309](https://github.com/opentofu/opentofu/issues/3309) | No. The aws provider's new `List Resource`/`Action` entries are optional extras. Every resource above is an ordinary managed resource. |
| `enabled` meta-argument, provider `for_each`, `-exclude` | No | Yes | Convenience only. |

**Recommendation:** use OpenTofu ≥ 1.13 or Terraform ≥ 1.10. Either works. Choose OpenTofu if you want state encryption and an MPL licence. Choose Terraform if you'd rather match the exam and blog ecosystem. Use `hashicorp/aws ~> 6.75` as the main provider, and add `hashicorp/awscc` only for `awscc_bedrock_prompt_version`. Budget about 5.5 h for the workarounds.

## Sources

- aws provider CHANGELOGs: [main (6.x)](https://github.com/hashicorp/terraform-provider-aws/blob/main/CHANGELOG.md), [v5.100.0](https://github.com/hashicorp/terraform-provider-aws/blob/v5.100.0/CHANGELOG.md), [v4.67.0](https://github.com/hashicorp/terraform-provider-aws/blob/v4.67.0/CHANGELOG.md), [v3.76.1](https://github.com/hashicorp/terraform-provider-aws/blob/v3.76.1/CHANGELOG.md)
- aws resource docs: [website/docs/r](https://github.com/hashicorp/terraform-provider-aws/tree/main/website/docs/r). Rendered at `registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/<name>`, e.g. [bedrockagentcore_gateway_target](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/bedrockagentcore_gateway_target)
- awscc: [CHANGELOG](https://github.com/hashicorp/terraform-provider-awscc/blob/main/CHANGELOG.md), [resource docs](https://github.com/hashicorp/terraform-provider-awscc/tree/main/docs/resources), [all_schemas.hcl (GatewayTarget suppressed)](https://github.com/hashicorp/terraform-provider-awscc/blob/main/internal/provider/all_schemas.hcl)
- AWS: [AgentCore observability](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/observability-configure.html) · [Web Search connector](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway-target-connector-web-search-tool.html) · [KB Aurora prerequisites](https://docs.aws.amazon.com/bedrock/latest/userguide/knowledge-base-setup-rds.html) · [Rerank](https://docs.aws.amazon.com/bedrock/latest/userguide/rerank-use.html)
- OpenTofu: [CHANGELOG main](https://github.com/opentofu/opentofu/blob/main/CHANGELOG.md), [v1.13](https://github.com/opentofu/opentofu/blob/v1.13/CHANGELOG.md), [v1.11](https://github.com/opentofu/opentofu/blob/v1.11/CHANGELOG.md), [v1.10](https://github.com/opentofu/opentofu/blob/v1.10/CHANGELOG.md), [v1.7 (state encryption)](https://github.com/opentofu/opentofu/blob/v1.7/CHANGELOG.md), [registry API](https://registry.opentofu.org/v1/providers/hashicorp/aws/versions)
