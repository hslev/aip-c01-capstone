# Floci vs LocalStack vs a real sandbox account for testing serverless AWS

Research for [#24](https://github.com/hslev/aws-learning-journey/issues/24) (child of map [#20](https://github.com/hslev/aws-learning-journey/issues/20)). The decision itself belongs to [#29](https://github.com/hslev/aws-learning-journey/issues/29).
Researched 2026-12-17 against the Floci docs and repo, LocalStack's docs, pricing page and announcements, the moto docs, and AWS docs and pricing pages. The service set comes from the [#7 resolution](https://github.com/hslev/aws-learning-journey/issues/7#issuecomment-7806281253). Both emulators move quickly: Floci releases twice a month. Re-check the per-service pages before relying on a row.

## TL;DR

- **Floci is real, and it is the strongest local option.** It is an MIT-licensed, Java/Quarkus AWS emulator (`floci/floci` image, port 4566). The repo was created on 2026-02-18, has about 32.6k stars, and released 2.7.0 on 2026-12-15. It needs no account and no token. It claims about 24 ms startup, about 13 MiB idle memory and a roughly 90 MB image.
  - It emulates the **plumbing** of this capstone with real behaviour: S3 → EventBridge → Step Functions with task tokens, Lambda in real AWS base images, DynamoDB, the Aurora PostgreSQL Data API against a real Postgres container, API Gateway REST with authorizers, Cognito user pools issuing RS256 JWTs (groups claim, pre-token V2 trigger), Athena on a DuckDB engine over Iceberg, Secrets Manager, AppConfig and Scheduler.
- **Floci only stubs the parts the exam is about.** Bedrock inference, Guardrails evaluation, Knowledge Bases, BDA, AgentCore Runtime/Gateway/Policy, Comprehend PII, Lake Formation cell-filter enforcement and Identity Pool credential vending all need real AWS. So do API Gateway response streaming and Iceberg CTAS/`OPTIMIZE`.
- **LocalStack is a poor fit now.**
  - Since 2026-03-23 every image needs an auth token, and the open-source repo is archived.
  - The free **Hobby** plan is non-commercial only, and it **excludes Cognito, RDS/Data API, Athena, Glue, Lake Formation, AppConfig, Bedrock and IAM enforcement**.
  - The Base plan ($39/licence/month on an annual plan, $45 monthly) costs more than the whole $30 AWS budget, and it still lacks Athena, Glue, Lake Formation and Bedrock (Ultimate tier only).
- **moto** still fits for in-process unit tests of thin boto3 adapters (S3, DynamoDB, EventBridge, Step Functions API calls). It does **not** execute Athena or RDS Data SQL; it returns canned results.
- **A real sandbox account** is required anyway for the Bedrock/AgentCore half. It fits the budget: a light dev workload costs about $15–28/month per the [#3 budget research](https://github.com/hslev/aws-learning-journey/blob/research/budget-fit-services/research/budget-fit-services.md). Test traffic is mostly inside free tiers. Model tokens and BDA pages are the main cost drivers.
- **Recommendation (input to #29):** use three layers.
  1. Unit tests on fakes at the domain seams, plus moto where a boto3 call shape matters.
  2. **Floci** for local and per-PR integration tests of the plumbing, including `tofu apply` against it.
  3. The **real sandbox** for the AI services and the access-control guarantees, run on demand or nightly, plus the Step Functions **TestState API** with mocks for state-machine logic.

  Drop LocalStack.

## What Floci is (verified)

| Fact | Value | Source |
|---|---|---|
| Repo | `floci-io/floci`: Java (Quarkus + GraalVM native), **MIT** | [GitHub](https://github.com/floci-io/floci), GitHub API `repos/floci-io/floci` |
| Age / activity | Created 2026-02-18. Last push 2026-12-17. About 7.7k commits, 100+ contributors, 141 open issues + PRs | GitHub API |
| Releases | 2.5.0 (2026-11-15), 2.6.0 (2026-11-30), 2.7.0 (2026-12-15). Stable releases ship on the 15th and the last day of each month | GitHub releases, README |
| Services | 138 claimed, including Lake Formation (since 2.0.0), Comprehend (2.0.0), AgentCore (1.7.0), Athena/Glue/Bedrock (1.5.4) | [floci.io/aws](https://floci.io/aws/) |
| Footprint | About 24 ms startup, about 13 MiB idle memory, about 90 MB image (LocalStack: about 3.3 s, about 143 MiB, about 1.0 GB). These are Floci's own benchmark figures. | README, [floci.io/aws](https://floci.io/aws/) |
| Usage | `docker run -p 4566:4566 floci/floci:latest`, with dummy credentials and `AWS_ENDPOINT_URL=http://localhost:4566`. Storage modes: `memory`, `persistent`, `hybrid`, `wal` | README, [quick start](https://floci.io/floci/getting-started/quick-start/) |
| Testcontainers | Python `testcontainers-floci` 0.1.1, Node `@floci/testcontainers` 0.1.0, Java and .NET (Go in progress) | README |
| IaC | Works through the standard `hashicorp/aws` provider (~> 6.0) with an `endpoints` block and skip flags. "The endpoint must be configured for every AWS service used." Compatibility test suites: Terraform 67, OpenTofu 41, CDK 20. No `tflocal`-style wrapper is documented. | [Terraform guide](https://floci.io/floci/getting-started/terraform/), README |
| Lambda + Docker | The default executor needs the Docker socket. Functions run in `public.ecr.aws/lambda/<runtime>` images. A Kubernetes executor exists for CI without docker.sock. The process executor only runs `provided.*` runtimes. | [Lambda](https://floci.io/floci/services/lambda/) |

Maturity caveat: Floci is about 10 months old, ships fast, and its fidelity claims come from its own docs. Treat a green Floci test as "the wiring is right", not "AWS will behave the same".

## LocalStack today (verified)

- **Auth token mandatory:** "Starting March 23, 2026, LocalStack for AWS will ship as a single, unified container image." Access to the latest releases requires authentication, CI included. CI should use a CI Auth Token stored as `LOCALSTACK_AUTH_TOKEN`. ([announcement](https://blog.localstack.cloud/localstack-single-image-next-steps/))
- **Repo archived:** the `localstack/localstack` README says "this repository is now archived and read-only". The GitHub API confirms `archived: true` (last push 2026-03-23). You can pin a pre-2026.03 image, but it gets no updates or security patches.
- **Plans** ([pricing](https://www.localstack.cloud/pricing)):
  - **Hobby:** free, "for hobbyists & other non-commercial usage", 30+ services, CI allowed under Fair Usage.
  - **Base:** $39/licence/month annual ($45 monthly), 55+ services.
  - **Ultimate:** $89/licence/month, 110+ services.
- **Hobby coverage against our set** ([licensing](https://docs.localstack.cloud/aws/licensing/)):
  - Included: S3, Lambda, DynamoDB, Step Functions, EventBridge, Scheduler, API Gateway REST, Secrets Manager.
  - **Not included:** Cognito (user pools and identity pools), RDS + Data API, Athena, Glue, Lake Formation, Bedrock, AppConfig, IAM policy enforcement.
  - Base adds Cognito, RDS and AppConfig. Athena, Glue, Lake Formation and Bedrock are Ultimate only.
- **Where LocalStack is good:**
  - Step Functions: `.waitForTaskToken` support, `SendTaskSuccess` and `TestState` implemented, `SFN_MOCK_CONFIG` mocked integrations ([docs](https://docs.localstack.cloud/aws/services/stepfunctions/)).
  - Bedrock (Ultimate): mock mode, or a proxy to an OpenAI-compatible server. `ApplyGuardrail` and the guardrail operations are not implemented ([docs](https://docs.localstack.cloud/aws/services/bedrock/)).

## Per-service coverage

Legend: **Real** = behaves like AWS (executes). **Partial** = works with documented gaps. **Stub** = API shape only, canned results. **No** = not available. "LS Hobby" is the only LocalStack tier that fits the budget.

| Capability (#7) | Floci | LocalStack Hobby | moto | Real sandbox cost |
|---|---|---|---|---|
| S3: presigned upload, lifecycle, EventBridge notifications | **Real.** Presigned PUT/POST validated. Lifecycle *expiration* runs on a 60 s sweep; transitions are stored but not applied. S3 → EventBridge is in source with integration tests (`S3EventBridgeIntegrationTest`), but the docs page doesn't describe it. [S3](https://floci.io/floci/services/s3/) | Real | Real-ish (in-process) | Cents |
| EventBridge: S3 events → SFN, `ClaimSettled` on the default bus | **Real.** Rules can start an unqualified SFN ARN; `Input`/`InputPath`/`InputTransformer` work. Aliases and versions are not valid targets. Retries are in memory. [EventBridge](https://floci.io/floci/services/eventbridge/) | Real | Partial | AWS service events free; custom $1/M |
| Step Functions Standard + task tokens | **Real.** `.waitForTaskToken`, `SendTaskSuccess/Failure/Heartbeat`, Map/Parallel, JSONata, `SFN_MOCK_CONFIG`. Gaps: waits and retry delays **capped at 30 s** (configurable); `dynamodb:query` unsupported; `rdsdata` only `executeStatement`; no Bedrock integration described. [SFN](https://floci.io/floci/services/step-functions/) | Real (+ TestState, mocks) | Opt-in execution (`execute_state_machine`); `send_task_success` implemented; task-token flow undocumented. [moto SFN](https://docs.getmoto.org/en/latest/docs/services/stepfunctions.html) | 4,000 transitions/month free, then $0.025/1K |
| Lambda (Python, Powertools) | **Real.** AWS base images in Docker; host architecture by default (honouring `arm64` is opt-in); response streaming supported; code signing not enforced | Real | Partial | Free tier (1M requests) |
| DynamoDB | **Real** (GSI/LSI, TTL, transactions, Streams) | Real | Real-ish | Effectively $0 |
| Aurora PostgreSQL via Data API + Secrets Manager | **Real.** Real Postgres container. "Aurora PostgreSQL resources resolve to the same PostgreSQL execution path." Transactions supported. Gaps: no `arrayValue` params, no `formatRecordsAs=JSON`, one statement per call, 64 KB row cap. pgvector not mentioned. **No pause/resume or `DatabaseResumingException` simulation.** [RDS Data](https://floci.io/floci/services/rds-data/) | **No** (Base+) | **Stub**: "SQL statements are not executed by Moto". Only `execute_statement`. [moto](https://docs.getmoto.org/en/latest/docs/services/rds-data.html) | Storage $0.10/GB-month; $0.12/ACU-hr awake; Data API $0.35/M |
| API Gateway REST: Cognito authorizer, validation, throttling, **streaming** | **Partial.** Lambda proxy, TOKEN/REQUEST Lambda authorizers, Cognito authorizer (401 on missing, invalid or wrong-pool tokens), request validation, usage-plan throttling. **Response streaming is not implemented** ("execution responses are still buffered"). Stage/method throttles not enforced. [APIGW](https://floci.io/floci/services/api-gateway/) | Real (authorizer depth not documented) | Partial | $3.50/M (1M/month free for 12 months for new customers) |
| Cognito user pools: groups, pre-token V2 | **Real.** RS256 JWTs + JWKS, `cognito:groups` claim, pre-token-generation V2 trigger, hosted login with PKCE. Gaps: no refresh-token rotation, in-memory sessions. [Cognito](https://floci.io/floci/services/cognito/) | **No** (Base+) | Partial | Essentials: 10k MAU free |
| Cognito Identity Pool role mapping → user-scoped Athena creds | **No.** `GetCredentialsForIdentity` returns `UnknownOperationException`; role mappings are stored but not evaluated. [Cognito Identity](https://floci.io/floci/services/cognitoidentity/) | **No** | Partial | $0 |
| Athena v3 + Glue + Iceberg (`INSERT INTO`, CTAS, `OPTIMIZE`) | **Partial.** DuckDB sidecar runs real SQL; Iceberg `INSERT/UPDATE/DELETE/MERGE`, workgroups. **Iceberg CTAS and `OPTIMIZE` "not supported yet."** SQL dialect is DuckDB, not Trino. [Athena](https://floci.io/floci/services/athena/) | **No** (Ultimate) | **Stub**: "Queries are not executed by Moto". [moto](https://docs.getmoto.org/en/latest/docs/services/athena.html) | $5/TB scanned, 10 MB minimum per query |
| Lake Formation data cell filters | **Stub.** Grants and LF-Tags CRUD only; enforcement is only for Redshift Spectrum, behind a flag; "data cells filters are not evaluated". [LF](https://floci.io/floci/services/lakeformation/) | **No** | API only | $0 (Athena cost only) |
| Secrets Manager / AppConfig / Scheduler | **Real** | SM and Scheduler yes; **AppConfig no** | Real-ish | SM $0.40/secret/month; others about $0 |
| Comprehend DetectPiiEntities | **Stub.** Always "no PII found". [Comprehend](https://floci.io/floci/services/comprehend/) | Not listed | Has a service page | $0.0001/100 chars |
| Bedrock Converse (Sonnet/Haiku), prompt caching | **Stub**, or a proxy to an OpenAI-compatible endpoint (Converse/ConverseStream only), or a host CLI command. [Bedrock Runtime](https://floci.io/floci/services/bedrock-runtime/) | **No** (Ultimate: mock or proxy) | Control-plane pages only | Tokens (main cost driver) |
| Guardrails / `ApplyGuardrail` / grounding | **No evaluation**: "`guardrailConfig` and the guardrail headers are not evaluated"; control-plane CRUD only | **No** | — | $0.10–0.15/1K text units |
| Bedrock KB (Aurora pgvector, rerank), Prompt Management, BDA, batch inference | **No** (KB listed out of scope; BDA and Prompt Management not covered) | **No** | — | Per #3 |
| AgentCore Runtime / Gateway / Policy (Cedar) / Identity / Memory / Web Search / Observability | **Stub.** Runtime reaches `READY` and `InvokeAgentRuntime` returns a fixed body; Gateway is a registry only; no Cedar evaluation; JWTs not validated; Memory *events* are stored but memory records are not extracted; Web Search and Observability not covered. [AgentCore](https://floci.io/floci/services/bedrock-agentcore/) | **No** | — | About $1.50/month (per #3) |

## moto: where it still fits

- It runs in-process with no Docker and patches botocore, so it works with plain boto3 (the project rule). This makes it the fastest option for unit tests of a **thin adapter** whose value lies in the request shape: S3 keys and metadata, DynamoDB conditions, EventBridge `PutEvents` entries, `SendTaskSuccess` payloads.
- It should not be the source of truth for anything that executes logic:
  - Athena and RDS Data return queued canned results.
  - Step Functions execution is opt-in.
  - It has pages for bedrock, bedrock-agent, bedrock-agentcore, comprehend and lakeformation, but these are API shapes only. ([moto services](https://docs.getmoto.org/en/latest/docs/services/index.html))
- Overlap with Floci: Floci via `testcontainers-floci` covers the same adapters with more behaviour, at the cost of Docker. moto is optional. Pick one per layer so the test suite doesn't carry two emulators for the same thing.

## Step Functions without an emulator: AWS's own answer

- **Step Functions Local is unsupported.** AWS says it "does not provide feature parity" and suggests third-party emulators or the TestState API instead ([AWS](https://docs.aws.amazon.com/step-functions/latest/dg/sfn-local.html)).
- **TestState API**, enhanced in November 2025 ([AWS](https://docs.aws.amazon.com/step-functions/latest/dg/test-state-isolation.html)):
  - It tests one state, or a state inside a full definition (`stateName`), against the real service.
  - It accepts mocks validated against AWS API models (`fieldValidationMode` STRICT by default). With a mock, no IAM role is needed.
  - It supports `.waitForTaskToken`, `.sync`, Map and Parallel, **but only when mocked**.
  - It asserts Retry/Catch selection (`retryIndex`, `catchIndex`, `retryBackoffIntervalSeconds`).
  - It needs real AWS credentials (`states:TestState`). I didn't verify whether TestState calls are billed.

## Real sandbox account: spend profile within $30/month

- Baseline (from [#3](https://github.com/hslev/aws-learning-journey/blob/research/budget-fit-services/research/budget-fit-services.md)): about $15/month for the leanest light-dev combination, and about $28 with Aurora plus a Redshift-backed structured KB. The #7 set uses Aurora but not Redshift, so it lands in between.
- **Test-specific traffic is mostly free-tier:**
  - Step Functions: 4,000 transitions/month free.
  - Lambda: 1M requests free.
  - Cognito Essentials: 10k MAU free.
  - EventBridge: AWS service events free.
  - DynamoDB and S3: pennies.
- **Costs that scale with how often tests run:**
  1. Bedrock tokens, especially Sonnet. Use Haiku or Nova in tests, and keep fixtures small.
  2. BDA custom blueprints at $0.04/page. Cache extraction outputs, and re-run BDA only in a dedicated test.
  3. Aurora wake-ups. Each run that touches the Data API resumes the cluster (about 15 s) and keeps it awake until the auto-pause timeout (minimum 5 min), at $0.12/ACU-hr from 0.5 ACU. That is roughly a cent per wake, but a CI job that holds a connection open stops the pause.
  4. Guardrails text units and AgentCore Runtime seconds: cents.
- **Free Tier for new accounts** (post 2025-07-15): up to $200 credits over 6 months on the Free plan ([AWS Free Tier](https://aws.amazon.com/free/)). Useful runway, but don't design around it.
- **Guards:**
  - AWS Budgets alerts at $20 and $30 (from #3).
  - Real-AWS test jobs run on demand or nightly, not on every push.
  - A per-run resource prefix plus teardown, or one long-lived dev stack.
- **CI wiring** (GitHub OIDC deploy role) is already listed as built directly in the epic, so it isn't decided here.

## CI fit (GitHub Actions)

| | Floci | LocalStack Hobby | moto | Real sandbox |
|---|---|---|---|---|
| Secret needed | None | `LOCALSTACK_AUTH_TOKEN` (CI token, per user) | None | OIDC role |
| Start cost | About 90 MB pull, about 24 ms start (vendor figures). Docker socket needed for Lambda; GitHub-hosted Ubuntu runners have Docker | About 1 GB image, about 3.3 s start (Floci's figures) | pip install | Deploy time (minutes) |
| Terraform/OpenTofu | `hashicorp/aws` provider with an endpoints block for every service used; OpenTofu suite (41 tests) in repo | `tflocal` (not re-verified) | N/A | Native |
| Licence risk | MIT | Non-commercial terms; repo archived | Apache-2.0 (not re-verified) | AWS pay-as-you-go |

## Recommendation (facts for #29 to decide on)

1. **Unit layer (every push, no Docker):** domain core against in-memory fakes at the seams #7 already defines (extraction returns fields with confidence; PII returns entities with positions), plus fakes for "model", "retriever" and "agent tool" ports. Use moto only where a boto3 request shape is the thing under test. Step Functions definitions are unit-tested with the TestState API and mocks, which needs AWS credentials but no deployed resources. Alternatively, use Floci's `SFN_MOCK_CONFIG` if staying fully offline matters.
2. **Local and per-PR integration layer: Floci.** Run `tofu apply` of the plumbing stack against Floci, then drive these flows:
   - S3 upload → EventBridge → Standard state machine → task-token human-review callback.
   - The Aurora Data API repository against real Postgres.
   - API Gateway REST + Cognito authorizer + Lambda.
   - The `ClaimSettled` event → Athena Iceberg `INSERT INTO`.

   Bedrock, BDA, Comprehend and AgentCore stay behind their ports, replaced by fakes in this layer.
3. **Real sandbox layer (on demand or nightly, with budget alarms):** everything Floci stubs or skips:
   - Bedrock inference + prompt caching, Guardrails including contextual grounding, Bedrock KB on Aurora pgvector, Prompt Management, BDA blueprints.
   - AgentCore Runtime, Gateway, Policy (Cedar), Identity, Memory and Web Search; Comprehend.
   - The **Lake Formation cell filters** and **Identity Pool role mapping**. The access guarantee must be proven on real AWS.
   - API Gateway **response streaming**, Iceberg **CTAS/`OPTIMIZE`**, Aurora **pause/resume** with `DatabaseResumingException` retries, and step-level time-outs longer than Floci's 30 s wait cap.

   The evaluation suite also lives here.
4. **LocalStack: don't adopt.** Hobby lacks Cognito, RDS/Data API, Athena, Glue, Lake Formation and AppConfig. Paid tiers cost more than the entire AWS budget. It also adds a token secret and non-commercial licence terms. A pinned pre-2026 Community image is frozen and unpatched.

## Open points / not verified

- Whether the Postgres image behind Floci's RDS emulation ships **pgvector**. This affects only local tests of the Policy KB's raw SQL, since the KB itself isn't emulated. The likely fallback is a pgvector image config; not checked.
- Whether TestState API calls are billed.
- LocalStack Base/Ultimate depth for Cognito authorizers, pre-token V2 and Lake Formation enforcement. Not pursued, because those tiers exceed the budget.
- moto's licence and S3 → EventBridge support; `tflocal` behaviour on current LocalStack.
- Floci's benchmark numbers (startup, memory, image size) are self-reported.

## Newly surfaced questions (for the map, not decided here)

- **Async plain-boto3 + emulators:** how tests switch endpoints (`AWS_ENDPOINT_URL` env vs per-client config), and how moto's in-process patching interacts with the async wrapper around boto3 (executor threads). Belongs in the coding standards.
- **Real-AWS test account topology:** same account as dev with a per-run prefix, or a separate sandbox account under Organizations. This affects the OIDC role, budget alarms and teardown.
- **Gating of the real-AWS suite:** on demand, nightly, or pre-merge behind a label. This drives cost predictability.
