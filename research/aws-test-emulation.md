# Floci vs LocalStack vs a real sandbox account for testing serverless AWS (#24)

Researched 2026-12-17 against primary sources. Service set from #7's resolution (us-east-1). Statements about "not documented" mean the vendor's own docs page for that service doesn't mention the feature; they are not proof that it is missing.

## TL;DR

- **Floci** ([floci-io/floci](https://github.com/floci-io/floci)) is real: an MIT-licensed, Java/Quarkus (GraalVM native) AWS emulator, a drop-in for LocalStack on port 4566, no account or token. Repo created 2026-02-18, about 32.6k stars, 7.7k+ commits, 100+ contributors, releases twice a month (latest 2.7.0, 2026-12-15). Claims 138 services, about 24 ms startup, about 13 MiB idle, a ~90 MB image.
- **LocalStack** now needs an account and auth token for every image since 2026.03.0 (2026-03-23); the open-source repo is archived. The free **Hobby** plan is non-commercial and **excludes Cognito, RDS/RDS Data API, AppConfig, Athena, Glue, Lake Formation, Bedrock and X-Ray**. Getting those needs Base ($39–45/licence/month) or Ultimate ($89). Either costs more than the whole $30 AWS budget.
- **Neither emulator covers the AI core.** On both, Bedrock inference is a stub or a proxy to a local OpenAI-compatible model. There is no Knowledge Base Retrieve, ApplyGuardrail, BDA or Prompt Management. AgentCore is a control-plane registry with canned `InvokeAgentRuntime` on Floci and absent on LocalStack. Lake Formation fine-grained filters are not enforced on Athena by either. Bedrock, BDA, AgentCore, Guardrails, KB, Lake Formation cell filters and Cognito Identity Pool → Athena credentials must be tested against **real AWS**.
- **Recommendation:** a three-tier pyramid.
  1. **Unit:** pure domain code behind ports (no AWS), plus **moto** for boto3 adapter fakes and the **Step Functions TestState API** (mocked, real AWS validation) for ASL logic.
  2. **Local integration:** **Floci** in CI and locally for the "plumbing" services: S3, EventBridge (incl. S3 → EventBridge), Step Functions with task tokens, Lambda (real Docker runtimes), DynamoDB, API Gateway REST + Lambda proxy, Cognito user pools/JWT, Secrets Manager, AppConfig, Scheduler, RDS Data API on Aurora PostgreSQL (real Postgres container), Athena/Glue Iceberg basics.
  3. **Real sandbox:** a small, tagged set of end-to-end/contract tests in a dedicated AWS account, run on demand or nightly (not on every push), for everything AI and authorization-related. It fits in $30/month if Aurora stays paused and Bedrock calls are kept small.
  LocalStack is not worth it here: the free tier lacks half the set, and the paid tiers cost more than the AWS budget while still not emulating the AI services.

## 1. Per-service coverage

Legend: ✅ documented as working; ◐ partial / with caveats; ✗ not emulated, or stub only; n/a = not offered on the plan.

| Service (from #7) | Floci (free, MIT) | LocalStack Hobby (free, non-commercial) | LocalStack paid | moto | Real AWS needed? |
|---|---|---|---|---|---|
| S3 (presigned upload, lifecycle) | ✅ presigned GET/PUT/POST; lifecycle expiration applied by a background sweep, transitions stored but not applied [F-S3] | ✅ [LS-lic] | ✅ | ✅ | No |
| S3 → EventBridge notifications | ✅ `EventBridgeConfiguration` handled in `S3Controller`, with dedicated integration tests (`S3EventBridgeIntegrationTest`, event-shape test); feature issue #140 closed [F-src] | ✅ (not re-verified) | ✅ | ◐ | No |
| EventBridge (rules → Step Functions, `ClaimSettled` on default bus) | ✅ rules start an unqualified state machine ARN; `Input`/`InputPath`/`InputTransformer`; aliases and versions not supported as targets; pending retries in memory [F-EB] | ✅ [LS-lic] | ✅ | ◐ (no real delivery to SFN) | No |
| EventBridge Scheduler (`OPTIMIZE` trigger) | ✅ groups, flexible windows, retry, DLQ [F-repo] | ✅ | ✅ | ✅ API only | No |
| Step Functions Standard + `.waitForTaskToken` | ✅ ASL execution, task tokens, `SendTaskSuccess/Failure/Heartbeat`, JSONata, Map/Parallel, `SFN_MOCK_CONFIG` mocks. Caveats: waits/retry delays capped at 30 s by default; `dynamodb:query` integration unsupported; only `rdsdata:executeStatement` routed; no Bedrock integration documented [F-SFN] | ✅ `.waitForTaskToken` on Lambda/SNS/SQS/EventBridge/SDK integrations; mocked integrations via `SFN_MOCK_CONFIG`; JSONata; 35/37 ops [LS-SFN] | ✅ | ◐ executes ASL only with `execute_state_machine: True`; `SendTaskSuccess` implemented [moto-SFN] | No (ASL logic also testable with TestState) |
| Lambda (Python, Powertools) | ✅ real AWS runtime images in Docker, warm pool [F-repo] | ✅ | ✅ | ◐ (needs Docker) | No |
| DynamoDB | ✅ GSI/LSI, transactions, TTL, Streams → Lambda [F-repo] | ✅ | ✅ | ✅ | No |
| API Gateway REST (Cognito authorizer, validation, throttling, **response streaming**) | ◐ Lambda proxy ✅; request validation ✅; usage-plan key throttles ✅; Cognito authorizer rejects bad/missing tokens (401); **response streaming not implemented** (`STREAM` accepted but buffered); stage/method throttles not enforced [F-APIGW] | ✅ REST (not re-verified in depth) | ✅ | ◐ API only | Streaming: yes |
| Cognito user pools (groups, pre-token V2) | ✅ RS256 JWTs + JWKS, `cognito:groups` in access token, pre-token-generation V2 trigger, hosted login with PKCE; no refresh-token rotation, in-memory sessions [F-Cog] | n/a (Base+) [LS-lic] | ◐ JWKS documented; `cognito:groups` claim and pre-token V2 not documented [LS-Cog] | ◐ | No (but final check on real) |
| Cognito Identity Pools → user-scoped Athena credentials | ◐ `cognitoidentity` service page exists; role mapping → Lake Formation enforcement not emulated (see LF) | n/a | ◐ | ◐ | **Yes** |
| Aurora PostgreSQL via **RDS Data API** + Secrets Manager | ◐ PostgreSQL and Aurora PostgreSQL run on a real Postgres container; Execute/BatchExecute/transactions; credentials from a local secret. No `arrayValue`, no `formatRecordsAs=JSON`, one statement per call, no `generatedFields` on PG; pgvector not mentioned [F-RDS] | n/a (Base+) | ✅ (not re-verified) | ✗ SQL not executed; returns queued canned results [moto-RDS] | Pause/resume (`DatabaseResumingException`) behaviour: yes |
| Secrets Manager | ✅ [F-repo] | ✅ | ✅ | ✅ | No |
| AppConfig (+ AppConfigData) | ✅ [F-repo] | n/a (Base+) | ✅ | ✅ | No |
| Athena v3 + Glue Catalog + **Iceberg** | ◐ DuckDB sidecar runs real SQL; Iceberg v2 `CREATE TABLE`, `INSERT INTO`/`MERGE`; **Iceberg CTAS and `OPTIMIZE` not supported yet** [F-Ath] | n/a (Ultimate) | ◐ (not re-verified) | ◐ API only, no query engine | CTAS/OPTIMIZE: yes |
| **Lake Formation** data cell filters (row/column) | ✗ state stored, enforcement only for Redshift Spectrum behind a flag; "Column grants, LF-Tags and data cells filters are not evaluated" [F-LF] | n/a | ✗ `CreateDataCellsFilter` not implemented; 9/69 ops [LS-LF] | ◐ API only | **Yes** |
| Bedrock Runtime (Claude Converse, prompt caching) | ◐ stub, OpenAI-compatible proxy (Converse/ConverseStream only), or local CLI; `guardrailConfig` not evaluated [F-BR] | n/a | ◐ Ultimate: mock / proxy to Ollama etc.; Converse + InvokeModel; no ConverseStream, no ApplyGuardrail [LS-BR] | ◐ | **Yes** |
| Bedrock KB Retrieve, Guardrails `ApplyGuardrail`, Prompt Management, BDA | ✗ KBs out of scope; guardrail lifecycle (control plane) only [F-BR] | n/a | ✗ [LS-BR] | ◐ control-plane APIs | **Yes** |
| AgentCore Runtime/Gateway/Policy/Identity/Memory/Web Search | ✗ control-plane registry; `InvokeAgentRuntime` returns a fixed body; Memory events stored but no memory-record extraction; JWT not validated; Web Search, Observability and Cedar evaluation not mentioned [F-AC] | n/a | ✗ not listed | ◐ `bedrock-agentcore` control-plane mocks | **Yes** |
| Comprehend DetectPiiEntities | ✗ canned, "always report no PII found" [F-Comp] | n/a | — | ◐ | **Yes** (or fake behind the seam) |
| Observability (X-Ray, CloudWatch) | ◐ services listed | CloudWatch ✅, X-Ray n/a | ✅ | ◐ | Yes for GenAI Observability |

**What must hit real AWS regardless:** Bedrock models (Claude Sonnet/Haiku, Titan embeddings, Cohere Rerank), Bedrock Knowledge Base on Aurora pgvector, Guardrails (incl. `ApplyGuardrail` and contextual grounding), Prompt Management, BDA blueprints, all of AgentCore (Runtime, Gateway + Cedar Policy, Identity, Memory strategies, Web Search, Observability), Lake Formation cell filters through Athena with Identity Pool credentials, API Gateway response streaming, Comprehend PII, Macie, Aurora auto-pause/resume behaviour.

## 2. Licensing, cost and maturity

| | Floci | LocalStack | moto | Real sandbox |
|---|---|---|---|---|
| Licence | MIT [F-repo] | Proprietary unified image; OSS repo archived 2026-03-23 [LS-repo] | Apache-2.0 | n/a |
| Account / token | None; dummy credentials | `LOCALSTACK_AUTH_TOKEN` required since 2026.03.0 (2026-03-23); CI should use a CI auth token in a secret [LS-blog] | None | AWS account; GitHub OIDC role |
| Price | $0 | Hobby $0 (non-commercial, 30+ services); Base $39/licence/month annual ($45 monthly), 55+ services; Ultimate $89, 110+ services; "no longer differentiates plans using CI credits" [LS-price] | $0 | Usage-based (see §4) |
| Maturity | Young (Feb 2026) but very active: twice-monthly releases, 7.7k+ commits, 141 open issues; per-service docs list exact gaps | Mature emulation, but the free path has shrunk | Mature; in-process Python | The reference |

Pinning an old token-free LocalStack image (≤ 4.14.0, Feb 2026) still works but gets no updates or security fixes.

## 3. Startup, CI fit, IaC

- **Startup/footprint:** Floci claims ~24 ms startup, ~13 MiB idle and a ~90 MB image, against its own measurement of LocalStack at ~3.3 s, ~143 MiB and ~1.0 GB [F-repo]. These are vendor numbers; I did not benchmark them.
- **GitHub Actions:** Floci runs as a plain service container (`floci/floci:<pinned>`, port 4566) with no secrets. Docker-backed services (Lambda, RDS) need the Docker socket mounted, which means running via `docker run` in a step, or Testcontainers, rather than a `services:` block. Use `memory` storage for speed, a pinned tag for reproducibility, and `latest-compat` if init hooks need the AWS CLI or boto3 [F-repo]. Testcontainers packages exist for Python (`testcontainers-floci` 0.1.1) and Node (`@floci/testcontainers` 0.1.0), both early versions. LocalStack in CI needs `LOCALSTACK_AUTH_TOKEN` as a repo secret, and on Hobby the non-commercial terms apply.
- **Terraform/OpenTofu:** Floci works with the standard `hashicorp/aws` provider pointed at its endpoint; the repo runs Terraform (67), OpenTofu (41) and CDK (20) compatibility tests [F-repo]. LocalStack offers `tflocal`. Either way, you apply the same modules with an endpoint override; plan for a provider-endpoint override file per environment.

## 4. Real sandbox spend profile (≤ $30/month)

Figures from the earlier budget research (branch `research/budget-fit-services`) and AWS pricing pages:

- **Free or near-zero at test scale:** Lambda, Step Functions Standard (4,000 free transitions/month, then $0.000025 each [AWS-SFN-price]), DynamoDB on-demand, EventBridge, S3, Cognito Essentials (10k MAU free), Glue Catalog, AppConfig, AgentCore Gateway/Policy/Identity (cents).
- **Fixed:** Secrets Manager $0.40/secret/month; Aurora storage $0.10/GB-month while paused (0 ACU), $0.12/ACU-hour while awake.
- **Variable (the real risk):** Bedrock tokens (Claude Haiku 4.5 $1/$5 per 1M in/out; Sonnet much more), BDA custom output $0.04/page, Comprehend PII $0.0001/100 chars (3-unit minimum), Athena $5/TB (10 MB minimum per query), AgentCore Runtime per vCPU-second.
- **Avoid:** NAT gateways (~$33/month), public IPv4 ($3.65/month each), anything that keeps Aurora awake (open connections, RDS Proxy).
- **New-account free plan:** $100 of credits (up to $200), but the account closes after 6 months or when credits run out, and the free plan is limited to select services [AWS-free]. A Paid-plan account is needed for the full service set.
- **Guardrails for tests:** an AWS Budgets alert at $20/$30; run the real-AWS suite on demand or nightly, not on every push; use Haiku and tiny fixtures in tests; tear down ephemeral stacks; keep Aurora at auto-pause. Expect about $10–20/month in total at light dev and test volume.

Also useful against real AWS: the **Step Functions TestState API** unit-tests individual states or a state within a full definition, with **mocked** integrations validated against AWS API models (STRICT mode). It covers Map, Parallel, `.sync` and `.waitForTaskToken` when mocked. AWS lists Step Functions Local as "unsupported" with no feature parity [AWS-SFN-local, AWS-TestState]. TestState needs AWS credentials, but a mock removes the need for an execution role.

## 5. Where moto still fits

moto is in-process (no container) and covers every boto3 client in the set at the API level, including `bedrock-agentcore`, `lakeformation` and `rds-data` [moto-idx]. It is the right tool for fast **adapter unit tests** (does my repository call `PutItem` with the right shape, does my handler cope with `ConditionalCheckFailed`). It is wrong for behaviour that crosses services: rds-data doesn't execute SQL (canned queue) [moto-RDS], and Step Functions only executes when explicitly enabled [moto-SFN]. Use it under the ports-and-adapters seams; let Floci cover cross-service flows.

## Open questions surfaced

1. **Plain boto3 async + emulators:** the standing preference is async-first Python on plain boto3 (no aioboto3). How tests switch endpoints (`AWS_ENDPOINT_URL` vs per-client config) and how moto's in-process mocking interacts with the async wrapper (threads/executors) should be settled in the coding standards.
2. **Real-AWS test account topology:** same account as dev with a prefix, or a separate sandbox account under Organizations? This affects the OIDC deploy role, budget alerts and cleanup.
3. **Cadence and gating of the real-AWS suite:** on demand, nightly or pre-merge with a label? It drives cost predictability.
4. **Floci Cognito Identity Pools and API Gateway Cognito authorizer depth** were only partially verified from the docs; a spike against the actual flow would confirm them.

## Sources

- [F-repo] Floci README: https://github.com/floci-io/floci ; services overview: https://floci.io/aws/ ; repo metadata via GitHub API (created 2026-02-18, releases 2.5.0–2.7.0 on 2026-11-15, 11-30, 12-15).
- [F-src] Floci source: `src/main/java/io/floci/aws/services/s3/S3Controller.java`, `src/test/java/io/floci/aws/services/s3/S3EventBridgeIntegrationTest.java`; issues floci-io/floci#140, #9135.
- [F-S3] https://floci.io/floci/services/s3/
- [F-EB] https://floci.io/floci/services/eventbridge/
- [F-SFN] https://floci.io/floci/services/step-functions/
- [F-APIGW] https://floci.io/floci/services/api-gateway/
- [F-Cog] https://floci.io/floci/services/cognito/
- [F-RDS] https://floci.io/floci/services/rds-data/
- [F-Ath] https://floci.io/floci/services/athena/
- [F-LF] https://floci.io/floci/services/lakeformation/
- [F-BR] https://floci.io/floci/services/bedrock-runtime/
- [F-AC] https://floci.io/floci/services/bedrock-agentcore/
- [F-Comp] https://floci.io/floci/services/comprehend/
- [LS-repo] https://github.com/localstack/localstack (archived; README notice)
- [LS-blog] https://blog.localstack.cloud/localstack-single-image-next-steps/
- [LS-price] https://www.localstack.cloud/pricing
- [LS-lic] https://docs.localstack.cloud/aws/licensing/
- [LS-SFN] https://docs.localstack.cloud/aws/services/stepfunctions/
- [LS-Cog] https://docs.localstack.cloud/aws/services/cognito-idp/
- [LS-LF] https://docs.localstack.cloud/aws/services/lakeformation/
- [LS-BR] https://docs.localstack.cloud/aws/services/bedrock/
- [moto-idx] https://docs.getmoto.org/en/latest/docs/services/index.html
- [moto-SFN] https://docs.getmoto.org/en/latest/docs/services/stepfunctions.html
- [moto-RDS] https://docs.getmoto.org/en/latest/docs/services/rds-data.html
- [AWS-SFN-local] https://docs.aws.amazon.com/step-functions/latest/dg/sfn-local.html
- [AWS-TestState] https://docs.aws.amazon.com/step-functions/latest/dg/test-state-isolation.html
- [AWS-SFN-price] https://aws.amazon.com/step-functions/pricing/
- [AWS-free] https://aws.amazon.com/free/
- Budget figures: `research/budget-fit-services.md` on branch `research/budget-fit-services`.
