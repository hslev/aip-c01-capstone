# Strands on AgentCore Runtime with Gateway, Cedar and Memory

Research for [#151](https://github.com/hslev/aip-c01-capstone/issues/151) (child of map #148). Researched 2026-12-29 from AWS documentation and pricing pages, and from the Strands, bedrock-agentcore SDK, hashicorp/aws provider and Floci sources at the commits linked below. Nothing was deployed or called: anything only a real call can show is listed under [Not verified](#not-verified). Prices are us-east-1 list prices.

## Short answer

- **It fits the repo.** A Strands agent deploys to Runtime as a zip from S3, without a container or a VPC. `hashicorp/aws` 6.75 has resources for Runtime, Gateway, targets, Policy and Memory.
- **Run it in the background.** API Gateway stops waiting after 29 s by default. Runtime has no result delivery of its own, so the agent (or a workflow around it) stores the recommendation, and the existing live update tells the page to refetch.
- **Identity is the main open decision.** A Runtime accepts *either* an IAM-signed call *or* a user token, never both. The AWS SDK and Step Functions can only make the IAM-signed call. The user-token route needs a plain HTTPS request.
- **Cedar sees the Adjuster only if the Gateway receives the Adjuster's token.** With IAM it sees only the agent's role. Tool Lambdas never receive the user automatically in either case.
- **A Knowledge Base on Aurora cannot be a direct Gateway tool.** The connector covers only Bedrock *Managed* Knowledge Bases, so ours needs a tool Lambda.
- **Two defaults must be changed:** Strands puts prompts and tool data into traces unless told not to, and it has no iteration cap unless one is passed per call.
- **Memory isn't needed for "regenerate with a note".** That can pass the previous recommendation and the note as input. Memory adds learning *across* claims.
- **AgentCore costs cents to a few dollars a month** at 5 runs a day. Model tokens come on top and aren't estimated here.

## 1. Deployment

| Topic | Finding | Source |
|---|---|---|
| Package | Zip in S3 (direct code deployment) or container image in ECR | [code deploy][code-deploy] |
| Zip limits | 250 MB zipped, 750 MB unzipped | [code deploy][code-deploy] |
| Python | 3.12, 3.13 and 3.14 | [supported runtimes][runtimes] |
| Architecture | ARM64 by default, so native wheels must be built for `aarch64-manylinux2014`; x86_64 only on platform V2 | [code deploy][code-deploy], [how it works][how] |
| Size of a session | 2 vCPU and 8 GB by default | [how it works][how] |
| Isolation | One microVM per `runtimeSessionId`, which must have at least 33 characters | [how it works][how], [limits][limits] |
| Time limits | Synchronous request 15 min, streaming 60 min, background job 8 h; payload 100 MB | [limits][limits] |
| Session lifetime | Idle timeout 900 s by default (60 to 28,800); maximum lifetime 28,800 s by default | [lifecycle][lifecycle] |

**Contract.** The code either uses `@app.entrypoint` from the bedrock-agentcore SDK or serves `POST /invocations` and `GET /ping` itself ([code deploy][code-deploy]).

**Cold start.** AWS publishes no general number. V1 startup grows with image size. V2 restores a prepared snapshot, which makes startup consistent, but creating or updating the runtime takes minutes ([V2][v2], [provider: runtime][tf-runtime]). On V2, anything computed before the snapshot (random values, times, credentials) is shared by all sessions, so clients must be created inside the handler ([V2][v2]). V2 also ties a session created with a user identity to that user and rejects others ([how it works][how]), so an Adjuster and a supervisor can't share one session.

**The documentation conflicts on the default platform.** AWS says new runtimes get V2 when the version is omitted ([how it works][how]); the provider says V1 ([provider: runtime][tf-runtime]). Set `platform_version` explicitly.

**OpenTofu resources** ([provider docs][tf-docs], [changelog][tf-changelog]):

| Need | Resource |
|---|---|
| Runtime | `aws_bedrockagentcore_agent_runtime` with `agent_runtime_artifact.code_configuration`; `network_mode = "PUBLIC"` fits ADR 0005 |
| Endpoint | `aws_bedrockagentcore_agent_runtime_endpoint` (optional; `DEFAULT` follows the latest version) |
| Gateway | `aws_bedrockagentcore_gateway`, `aws_bedrockagentcore_gateway_target` |
| Cedar | `aws_bedrockagentcore_policy_engine`, `aws_bedrockagentcore_policy` |
| Memory | `aws_bedrockagentcore_memory`, `aws_bedrockagentcore_memory_strategy` |
| Traces | `aws_xray_trace_segment_destination`, `aws_xray_indexing_rule` |

Gaps in the provider docs: no expiry setting for long-term memory records, and no committed CPU/memory baseline. Pass the S3 object's `version_id` so that a new zip triggers an update.

## 2. Invocation

**Runtime side.** `InvokeAgentRuntime` returns JSON or a stream of events ([invoke][invoke]). For background work, the handler starts a task, returns "accepted" at once, and `/ping` reports `HealthyBusy` so that the session isn't treated as idle ([long-running agents][long-run]). There is no built-in delivery of the result.

**API Gateway side.** The default limit is 29 s. A Regional REST API like ours can request a higher one, possibly in exchange for a lower account throttle quota ([timeout limit][apigw-timeout]). Response streaming is the other way past 29 s: up to 15 min, with a 5 min idle limit on Regional APIs ([streaming][apigw-stream]).

| Way to call it | Works with | How the result returns | Watch out for |
|---|---|---|---|
| Lambda waits for the answer | IAM or user token | In the response | The Lambda is billed for the whole wait; API Gateway's 29 s |
| Step Functions starts a Lambda with `.waitForTaskToken`; the agent calls `SendTaskSuccess` | IAM or user token | Into the workflow | Set `TimeoutSeconds`, or a silent agent hangs the execution |
| Step Functions calls Runtime directly (`aws-sdk:bedrockagentcore:invokeAgentRuntime`) | IAM only | Into the next state | Step Functions caps the wait for an API response, and `TimeoutSeconds` doesn't raise it; the docs give no number |
| Lambda starts a background task in Runtime and returns | IAM or user token | The agent writes it, or publishes an event | Nothing notices a dead run unless we build it |

Sources: AWS's [async patterns post][async-blog] for the first three, [supported SDK integrations][sfn-sdk], [request-response timeouts][sfn-patterns], [long-running agents][long-run]. The "user token" entries follow from section 3 and aren't shown in the AWS post.

- Step Functions passes at most 256 KiB between states ([quotas][sfn-quotas]).
- Its *optimized* AgentCore integration is for **harness**, a managed agent loop, not for a Strands agent on Runtime ([harness integration][sfn-harness]).
- The SDK turns an uncaught exception into a 500 whose body contains the exception text, and logs the traceback ([app.py][sdk-app]). This conflicts with ADR 0002 unless our handler catches everything.

## 3. Identity

### What each hop accepts

| Hop | Finding | Source |
|---|---|---|
| Caller to Runtime | IAM signature **or** JWT, one per runtime. With JWT, "you can't use the AWS SDK": send an HTTPS request with the bearer token | [invoke][invoke], [OAuth][oauth] |
| JWT check | Discovery URL plus at least one of audience (`aud`), client (`client_id`), scopes, or custom claims; all that are configured must pass | [JWT authorizer][jwt] |
| Runtime to agent code | The `Authorization` header arrives only if it is in the header allowlist | [header allowlist][headers] |
| Agent to Gateway | The agent adds the bearer token to its MCP client, or signs with IAM through `mcp-proxy-for-aws` | [Strands MCP transports][strands-mcp] |
| Gateway to tool Lambda | **Only the Gateway's service role.** No user token is passed on | [outbound auth][gw-out] |

**ID token or access token.** Our ID token carries the client ID in `aud` and has no `client_id` ([ID token][cog-id]); the access token is the reverse by default ([access token][cog-access]). So an ID token needs `allowed_audience`, not `allowed_clients`. AWS's Cognito walkthroughs use access tokens ([OAuth][oauth]), so ID-token support is implied, not shown. `cognito:groups` is in both. `custom:region` is only in the ID token unless a pre-token trigger adds it to the access token ([pre-token trigger][cog-pre]).

**Getting the Adjuster to a tool Lambda.** `Authorization` can't be propagated to targets. Two routes exist ([Gateway headers][gw-headers], [interceptors][gw-int]):

1. A Gateway request interceptor (a Lambda) reads the validated token and adds an allowlisted header such as the user ID. Its values override the client's.
2. The agent code sets a custom allowlisted header. This is only as trustworthy as the agent's code.

The Lambda reads it from `context.client_context.custom["bedrockAgentCorePropagatedHeaders"]`. Neither route should let the *model* supply the identity as a tool argument.

### What Cedar can check

- **With a JWT Gateway:** the principal is `AgentCore::OAuthUser` with the token's `sub` as ID, and every claim becomes a **string** tag. An array becomes its JSON text, so groups are matched with `like`, not `.contains()` ([principal examples][cedar-principal]). By that rule:

  ```cedar
  principal.hasTag("cognito:groups") && principal.getTag("cognito:groups") like "*\"adjuster\"*"
  ```

  Match the quotes too: a bare `*adjuster*` would also match a group such as `senior-adjuster`. This exact policy is derived from the rule, not copied from an AWS example.
- **With an IAM Gateway:** the principal is the agent's role, without tags. Cedar can then limit which tools the agent may call, but not by Adjuster ([policy scope][cedar-scope]).
- **In both cases** it can check tool arguments through `context.input` ([conditions][cedar-cond]). It doesn't filter the data a tool returns.

### If the run is in the background

Our tokens last one hour (`infra/stacks/foundation/sign_in.tf`). The documentation describes no way to refresh the *inbound* user token inside Runtime. A run of a few minutes that starts immediately fits. A queued, retried or redriven run may not, and Gateway then rejects its calls.

| Option | Cedar sees | Cost |
|---|---|---|
| **A.** The API Lambda sends the user's token to Runtime over HTTPS; Runtime starts a background task and keeps the token in memory | The Adjuster | No SDK or direct Step Functions call; can't be retried after expiry |
| **B.** The API Lambda checks the Adjuster, then starts the run with IAM and passes a verified user ID | The agent's role | Retries work; the per-user check lives in our code, not in Cedar |
| **C.** The workflow stores the user's token and passes it on | The Adjuster | The token lands in execution history, kept 90 days by default ([quotas][sfn-quotas]) |

Token exchange (on-behalf-of) needs an identity provider that supports RFC 8693 or RFC 7523. Cognito isn't named as one ([on-behalf-of][obo]).

## 4. Gateway

- **Lambda targets.** The tool schema is inline or in S3. It supports only `type`, `description`, `properties`, `required` and `items`: no enums, patterns or ranges, so the Lambda must validate. The event is the plain argument map, and the tool name arrives in the client context as `target___tool`. A call can take up to 15 min ([Lambda targets][gw-lambda], [limits][limits]).
- **A denial is a normal tool result, not an exception.** It has `isError: true` and the text `AuthorizeActionException - Tool Execution Denied: ...` ([Gateway with Policy][gw-policy]). Strands turns that into a tool result with status `error` ([mcp_client.py][strands-mcp-src]). The model reads it and may retry, work around it, or answer without the data. If a missing tool must stop the recommendation, our code has to check for it.
- **Policy behaviour.** Deny by default, and `forbid` wins. A `LOG_ONLY` mode records decisions without enforcing them. Denials show in metrics and spans, not in the Gateway's application logs ([policy metrics][policy-metrics]). Hiding denied tools from the tool list is best effort, not a security boundary.
- **Knowledge Base as a tool.** A connector offers retrieval directly, but only for Bedrock Managed Knowledge Bases ([connector][gw-kb]). Our KB on Aurora needs a Lambda target that calls `Retrieve`. That Lambda can also keep the citation fields the recommendation needs.

## 5. Structured output and iteration caps

- **Structured output:** `agent(prompt, structured_output_model=MyModel)` returns a validated Pydantic object in `result.structured_output`. Validation errors go back to the model, which **retries without limit** unless `structured_output_attempts` is set. If the model never produces the object, Strands forces one retry and then raises `StructuredOutputException` ([structured output][strands-so]).
- **Caps:** `limits={"turns": ..., "output_tokens": ..., "total_tokens": ..., "structured_output_attempts": ...}`, passed on each call. **There is no default** ([types/agent.py][strands-limits]). One turn is one model call plus its tools. Token limits are checked before a turn, so a run can overshoot.
- **Hitting a cap doesn't raise.** The result has a `stop_reason` such as `limit_turns` and no structured output, so the code must check both.
- **Per model call:** `BedrockModel(max_tokens=...)`.

These cover our `agent-iteration-cap` and `bedrock-max-tokens` rules.

## 6. Memory

| Strategy | Stores | Scope |
|---|---|---|
| Semantic | Facts | Across sessions |
| User preference | Preferences, with context and categories | Across sessions, per actor |
| Summary | Running summary | One session |
| Episodic | Situation, intent, actions and outcome, plus reflections across episodes | Episodes per session, reflections across |

Source: [built-in strategies][mem-strategies].

- Raw events (short-term memory) are always stored and expire after 7 to 365 days ([provider: memory][tf-memory]). Long-term records exist only with a strategy and are extracted asynchronously, so a new preference isn't available at once ([memory types][mem-types]).
- **Long-term records never expire by default.** An expiry of 31 days or more can be set ([record expiry][mem-ttl]), but the provider docs show no argument for it.
- The Strands session manager saves the conversation automatically ([Strands memory][mem-strands]). For us that means claim content in a second store, which the privacy and deletion rules would have to cover.
- Price: $0.75 per 1,000 long-term records a month, $0.50 per 1,000 retrievals, $1.00 per GB of events ingested ([pricing][pricing]). Cents at our volume; the real cost is build time and data handling.

**For the spec:** regenerating with a note needs only the stored previous recommendation and the note. User-preference memory would let a note on one claim influence later claims. Whether that is *wanted* in settlement recommendations is a product question.

## 7. Observability and ADR 0002

**What fits.** Runtime uses OpenTelemetry. The agent adds `aws-opentelemetry-distro` and starts through `opentelemetry-instrument` ([configure observability][obs]). Our code can keep using only `opentelemetry-api`.

**What differs:**

1. **No Lambda layer.** ADR 0002 gets the SDK from the Lambda layer. On Runtime the ADOT distro is a dependency inside the zip.
2. **Transaction Search is required for the agent's spans, and it is account-wide.** It moves *all* X-Ray spans, including those of the existing Lambdas, into CloudWatch Logs ([enable Transaction Search][ts-enable]). Spans cost $0.35 per GB, with 1% indexed free ([CloudWatch pricing][cw-price]).
3. **Content is on by default in Strands.** Prompts, messages and tool data go into spans. `OTEL_SEMCONV_STABILITY_OPT_IN=gen_ai_unredacted_attributes=` (an empty list) redacts them ([tracer.py][strands-tracer]). `STRANDS_OTEL_DISABLED` switches Strands' telemetry off completely ([config.py][strands-telemetry]).
4. **Don't enable the optional application-log delivery** for Runtime or Gateway: those records include request payloads or bodies ([Runtime data][obs-runtime], [Gateway data][obs-gateway]).
5. **Log retention.** Runtime writes to `/aws/bedrock-agentcore/runtimes/<agent_id>-<endpoint>` and its role may create that group ([permissions][perms]). Our 30-day rule needs OpenTofu to manage it.

Joining traces by `claim_id` still works, because the agent can set the same annotation. `traceparent` is also accepted on the call ([configure observability][obs]).

## 8. Cost and local work

### Cost at 5 runs a day (150 a month)

Rates: $0.1276 per vCPU-hour, $0.0169 per GB-hour, Gateway $0.005 per 1,000 calls, Policy $0.000025 per request ([pricing][pricing]). Billing follows what the session actually uses, per second ([how it works][how]). Waiting for the model is billed for memory but not CPU ([async patterns post][async-blog]).

| Case | Assumption | Per month |
|---|---|---|
| Ceiling | 1 min at full 2 vCPU, then 15 min idle, always at 8 GB | about $6.05 |
| More likely | 10 s of 1 vCPU, 0.5 GB for 16 min | about $0.40 |
| Gateway and Policy | 10 tool calls a run | about $0.05 |

These are calculations, not measurements. The idle time dominates, so a shorter idle timeout (minimum 60 s) or stopping the session after the run is the main lever. An interceptor or tool Lambdas add normal Lambda cost.

### What runs without AWS

| Part | Locally | On Floci |
|---|---|---|
| Agent loop | Yes: in-process with a fake model and plain Python tools | Same |
| Runtime HTTP contract | Yes: `app.run()` serves port 8080 ([code deploy][code-deploy]) | `InvokeAgentRuntime` returns a **fixed response**; our code doesn't run |
| Gateway and Cedar | Cedar rules can be tested with the open-source engine; not AgentCore's own claim mapping | Gateway is a registry only; no Policy evaluation is documented |
| User token check | No | Not validated |
| Memory | No extraction | Events stored; no long-term extraction |
| Model | A fake, or an OpenAI-compatible local model | Stub by default, or a proxy to such a model |

Source: [Floci AgentCore][floci-ac], [Floci Bedrock Runtime][floci-br]. Local tests can cover the agent and the tools. Token passing, Cedar denials and telemetry need a live check.

## Left for later tickets

1. **Identity route:** option A, B or C in section 3. This decides whether Cedar can check the Adjuster at all.
2. **What the per-user rule is.** If every Adjuster may run every tool on a claim they can already open, a check in the API Lambda may be enough, and Cedar's job is limiting the *agent*.
3. **Workflow or not:** Step Functions around the agent, or a Runtime background task. Includes who detects a dead run, and how a repeated click stays idempotent.
4. **What a denied or failed tool means:** stop, or a recommendation marked incomplete.
5. **Memory:** keep or cut, given that regeneration works without it.
6. **Transaction Search:** accept the account-wide change, or send agent spans to their own log group.
7. **Numbers:** turn and token caps, idle timeout, V1 or V2.

Suggested documentation changes, not made here: extend ADR 0002 with the ADOT-in-the-zip exception, the Strands redaction setting and the Transaction Search effect. The `telemetry-content-off` rule could name that setting.

## Not verified

**Only a real call can show:**

- That Runtime and Gateway accept a Cognito **ID** token through `allowed_audience`.
- That the `cognito:groups` tag has exactly the text form assumed in the Cedar example.
- Real cold start, memory use and run time for our agent.
- How long Step Functions waits for `InvokeAgentRuntime`.
- What happens to a run whose token expires between tool calls.
- Whether OpenTofu can create the runtime's log group in advance, to set retention.
- That no claim content is left in spans or logs after redaction, including in error messages.

**Undocumented or contradictory:**

- The default platform version (V1 or V2).
- Whether Cognito supports either token-exchange standard for on-behalf-of.
- Whether setting long-term memory expiry outside OpenTofu causes drift.

[code-deploy]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-get-started-code-deploy-python.html
[runtimes]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-code-deploy-supported-runtimes.html
[how]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-how-it-works.html
[limits]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/bedrock-agentcore-limits.html
[lifecycle]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-lifecycle-settings.html
[v2]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-v2-optimize.html
[invoke]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-invoke-agent.html
[long-run]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-long-run.html
[oauth]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-oauth.html
[jwt]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/inbound-jwt-authorizer.html
[headers]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-header-allowlist.html
[perms]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-permissions.html
[gw-out]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway-outbound-auth.html
[gw-headers]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway-headers.html
[gw-int]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway-interceptors-types.html
[gw-lambda]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway-add-target-lambda.html
[gw-policy]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/use-gateway-with-policy.html
[gw-kb]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway-target-connector-managed-kb.html
[obo]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/on-behalf-of-token-exchange.html
[cedar-principal]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/example-policies-principal.html
[cedar-scope]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/policy-scope.html
[cedar-cond]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/policy-conditions.html
[policy-metrics]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/observability-policy-metrics.html
[mem-strategies]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/built-in-strategies.html
[mem-types]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/memory-types.html
[mem-ttl]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/long-term-record-ttl.html
[mem-strands]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/strands-sdk-memory.html
[obs]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/observability-configure.html
[obs-runtime]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/observability-runtime-metrics.html
[obs-gateway]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/observability-gateway-metrics.html
[pricing]: https://aws.amazon.com/bedrock/agentcore/pricing/
[cw-price]: https://aws.amazon.com/cloudwatch/omni/pricing/
[ts-enable]: https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/Enable-TransactionSearch.html
[async-blog]: https://aws.amazon.com/blogs/machine-learning/asynchronous-patterns-for-calling-amazon-bedrock-agentcore-agents-in-serverless-pipelines/
[apigw-timeout]: https://repost.aws/knowledge-center/api-gateway-timeout-limit
[apigw-stream]: https://docs.aws.amazon.com/apigateway/latest/developerguide/response-transfer-mode.html
[sfn-sdk]: https://docs.aws.amazon.com/step-functions/latest/dg/supported-services-awssdk.html
[sfn-patterns]: https://docs.aws.amazon.com/step-functions/latest/dg/connect-to-resource.html
[sfn-quotas]: https://docs.aws.amazon.com/step-functions/latest/dg/service-quotas.html
[sfn-harness]: https://docs.aws.amazon.com/step-functions/latest/dg/connect-bedrockagentcore.html
[cog-id]: https://docs.aws.amazon.com/cognito/latest/developerguide/amazon-cognito-user-pools-using-the-id-token.html
[cog-access]: https://docs.aws.amazon.com/cognito/latest/developerguide/amazon-cognito-user-pools-using-the-access-token.html
[cog-pre]: https://docs.aws.amazon.com/cognito/latest/developerguide/user-pool-lambda-pre-token-generation.html
[tf-docs]: https://github.com/hashicorp/terraform-provider-aws/tree/1666bf4cdcd065b8665545eba88ac5e5511f3a39/website/docs/r
[tf-runtime]: https://github.com/hashicorp/terraform-provider-aws/blob/1666bf4cdcd065b8665545eba88ac5e5511f3a39/website/docs/r/bedrockagentcore_agent_runtime.html.markdown
[tf-memory]: https://github.com/hashicorp/terraform-provider-aws/blob/1666bf4cdcd065b8665545eba88ac5e5511f3a39/website/docs/r/bedrockagentcore_memory.html.markdown
[tf-changelog]: https://github.com/hashicorp/terraform-provider-aws/blob/1666bf4cdcd065b8665545eba88ac5e5511f3a39/CHANGELOG.md
[sdk-app]: https://github.com/aws/bedrock-agentcore-sdk-python/blob/f0390b993d9fa87c59ddede0f9515ed564faf0f1/src/bedrock_agentcore/runtime/app.py#L907-L908
[strands-so]: https://github.com/strands-agents/sdk-python/blob/e600ff0e41e49d1d8b1ad29179bd98db6767de76/site/src/content/docs/user-guide/sdk/agents/structured-output-behavior.mdx
[strands-limits]: https://github.com/strands-agents/sdk-python/blob/e600ff0e41e49d1d8b1ad29179bd98db6767de76/strands-py/src/strands/types/agent.py#L154
[strands-tracer]: https://github.com/strands-agents/sdk-python/blob/e600ff0e41e49d1d8b1ad29179bd98db6767de76/strands-py/src/strands/telemetry/tracer.py#L121
[strands-telemetry]: https://github.com/strands-agents/sdk-python/blob/e600ff0e41e49d1d8b1ad29179bd98db6767de76/strands-py/src/strands/telemetry/config.py#L52
[strands-mcp]: https://github.com/strands-agents/sdk-python/blob/e600ff0e41e49d1d8b1ad29179bd98db6767de76/site/src/content/docs/user-guide/sdk/tools/mcp-transports.mdx
[strands-mcp-src]: https://github.com/strands-agents/sdk-python/blob/e600ff0e41e49d1d8b1ad29179bd98db6767de76/strands-py/src/strands/tools/mcp/mcp_client.py
[floci-ac]: https://github.com/floci-io/floci/blob/932f275e2620989797f35a8c8ef0d91a7e4465f1/docs/services/bedrock-agentcore.md
[floci-br]: https://github.com/floci-io/floci/blob/932f275e2620989797f35a8c8ef0d91a7e4465f1/docs/services/bedrock-runtime.md
