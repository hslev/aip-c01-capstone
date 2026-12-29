# AgentCore Evaluations and Bedrock RAG evaluation jobs

Research for [#153](https://github.com/hslev/aip-c01-capstone/issues/153), part of map [#148](https://github.com/hslev/aip-c01-capstone/issues/148). Written 2026-12-29 against `main` at `f0bc0d0`, botocore 1.45.10, `hashicorp/aws` 6.75.0, and the source commits linked below.

Nothing here was run against AWS. It is reading of AWS docs, SDK source, price lists and repo code. See [Not verified](#not-verified). These are findings; [Left to later tickets](#left-to-later-tickets) lists what is still to decide.

## Short answer

1. **AgentCore `Evaluate` takes the spans in the request.** You send one session's OpenTelemetry spans as JSON and get scores back in the same call. The API itself has no CloudWatch input. CloudWatch is only the usual place to fetch spans from, and AWS's own SDK also has a path that skips it.
2. **The LLM evaluators need the content.** They read prompts, answers, tool arguments and tool results. With content redacted they have nothing useful to score. The trajectory matchers compare tool names only.
3. **Content can be captured for eval runs only**, most simply by running the agent inside the eval process and sending its in-memory spans. The deployed agent then stays content-free. `telemetry-content-off` as worded still needs a narrow exception, because it covers Strands everywhere.
4. **Content capture is on by default in both Strands and ADOT.** The agent on Runtime breaks `telemetry-content-off` unless both are switched off explicitly.
5. **Retrieve-only RAG jobs accept our own retrieval results**, or can query the Knowledge Base themselves. `ContextCoverage` needs an expected answer per question. No run time is documented.
6. **CitationPrecision doesn't exist in Bedrock judge jobs.** It exists only in retrieve-and-generate RAG jobs. One such job, fed our own answers, passages and citations, covers Faithfulness, CitationPrecision and Correctness together.
7. **Cost is about $0.50 to $0.90 per full run** with Nova Pro or Claude Haiku 4.5 as judge, and nearly $2 with Claude Sonnet 4.6, on the assumptions below. The agent's own model calls are extra.
8. **The CI role needs four new kinds of permission**: `Evaluate`, running the agent, the evaluation-job calls, and `iam:PassRole` on one Bedrock service role.

## AgentCore Evaluations, on demand

### Input and output

`POST /evaluations/evaluate/{evaluatorId}` is synchronous ([Evaluate](https://docs.aws.amazon.com/bedrock-agentcore/latest/APIReference/API_Evaluate.html)).

| Field | Content |
| --- | --- |
| `evaluationInput.sessionSpans` | 1 to 20,000 JSON spans of one session ([EvaluationInput](https://docs.aws.amazon.com/bedrock-agentcore/latest/APIReference/API_EvaluationInput.html)) |
| `evaluationTarget` | Optional `traceIds` or `spanIds`, to score only part of the session |
| `evaluationReferenceInputs` | Optional ground truth: `expectedResponse`, `assertions`, `expectedTrajectory.toolNames` |
| Response `evaluationResults[]` | `value`, `label`, `explanation`, `tokenUsage`, or `errorCode` and `errorMessage` |

- One evaluator per call, and at most 10 results. An agent with more than 10 tool calls needs several calls for a tool-level evaluator.
- A failed result can come back inside a successful response, so the scorer must check `errorCode`.
- Limits: 200 MB payload, 200,000 input tokens per evaluation, 1,200 built-in evaluations and 1,000,000 input tokens per minute ([quotas](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/bedrock-agentcore-limits.html)).
- In us-east-1 the built-in evaluators may route inference to other US Regions ([cross-region inference](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/evaluations-cross-region-inference.html)).

### Evaluators for a one-shot tool-using agent

Sources: [built-in evaluators](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/built-in-evaluators-overview.html), [ground truth](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/ground-truth-evaluations.html).

| Evaluator | Level | Ground truth | Fit |
| --- | --- | --- | --- |
| `Builtin.GoalSuccessRate` | Session | Optional `assertions` | Good. Assertions can state what a golden Claim must produce |
| `Builtin.TrajectoryExactOrderMatch`, `InOrderMatch`, `AnyOrderMatch` | Session | `expectedTrajectory` | Good. Programmatic, no LLM, zero tokens |
| `Builtin.ToolSelectionAccuracy` | Tool call | None | Good. One result per tool call |
| `Builtin.ToolParameterAccuracy` | Tool call | None | Good, not in the current plan |
| `Builtin.Correctness` | Trace | `expectedResponse` | Possible, but overlaps our own itemisation scorer |
| `Builtin.Faithfulness` | Trace | None | Possible, but overlaps the Bedrock job below |
| Helpfulness, Coherence, Conciseness and similar | Trace | None | Weak. They judge chat quality |

Built-in prompts and judge models can't be changed. A custom evaluator can (`aws_bedrockagentcore_evaluator` exists in the [provider](https://github.com/hashicorp/terraform-provider-aws/blob/v6.75.0/website/docs/r/bedrockagentcore_evaluator.html.markdown)).

### What it reads from the trace

AWS states: "To score a session, the service needs the conversation content: the model prompts, the model completions, and the tool inputs and outputs" ([telemetry](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/supported-frameworks-telemetry.html)).

For Strands spans ([Strands mapping](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/supported-frameworks-strands.html)):

| Read | From |
| --- | --- |
| User prompt | `gen_ai.user.message` event |
| Agent answer | `gen_ai.choice` event |
| Tool name | `gen_ai.tool.name` attribute |
| Tool arguments | `gen_ai.tool.message` event |
| Tool result | `gen_ai.choice` event on the tool span |
| Session | `session.id` attribute |

What reaches the judge, by level ([prompt templates](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/prompt-templates-builtin.html)):

- **Session** (GoalSuccessRate): all prompts, answers and tool calls, plus the available tools.
- **Trace**: earlier turns, the current prompt and tool calls, plus the answer.
- **Tool call** (ToolSelectionAccuracy): the prompt, earlier tool calls, the call being judged, plus the available tools.

GoalSuccessRate uses `gen_ai.tool.definitions` to check that called tools were available ([AWS blog](https://aws.amazon.com/blogs/machine-learning/evaluate-any-agent-framework-with-amazon-bedrock-agentcore-evaluations/)). Strands emits it only with the opt-in token `gen_ai_tool_definitions` ([tracer.py](https://github.com/strands-agents/sdk-python/blob/e600ff0e41e49d1d8b1ad29179bd98db6767de76/strands-py/src/strands/telemetry/tracer.py)).

### Does it need Transaction Search?

The docs say yes: it is a prerequisite for on-demand evaluation ([getting started](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/getting-started-on-demand.html)) and "Evaluation requires it in both delivery modes" ([telemetry](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/supported-frameworks-telemetry.html)).

The API shape says it isn't needed for spans you already hold: the request has no log group, and the SDK's `StrandsEvalsAgentCoreEvaluator` converts in-memory spans and calls `evaluate` with them ([evaluator.py](https://github.com/aws/bedrock-agentcore-sdk-python/blob/f0390b993d9fa87c59ddede0f9515ed564faf0f1/src/bedrock_agentcore/evaluation/integrations/strands_agents_evals/evaluator.py)). Whether the service checks the account setting anyway is undocumented. One call would tell.

If it is needed:

- It is an account and Region setting. The provider covers it with [`aws_xray_trace_segment_destination`](https://github.com/hashicorp/terraform-provider-aws/blob/v6.75.0/website/docs/r/xray_trace_segment_destination.html.markdown) plus a CloudWatch Logs resource policy ([setup](https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/Enable-TransactionSearch.html)). Destroying that resource doesn't revert the setting. An AWS blog says no Terraform resource exists; that is out of date.
- Spans take 2 to 5 minutes to become readable ([batch prerequisites](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/batch-evaluations-prereqs.html)).
- Agents created since 2026-07-20 write spans, content included, to the runtime's own log group ([telemetry](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/supported-frameworks-telemetry.html)).

Batch evaluation always reads from CloudWatch, so it can't avoid this.

## Trace content and `telemetry-content-off`

### The defaults are the wrong way round for us

- **Strands records content unless told not to.** Redaction is on only when `OTEL_SEMCONV_STABILITY_OPT_IN` contains `gen_ai_unredacted_attributes=`. An empty list turns every sensitive attribute into `[REDACTED]` ([tracer.py](https://github.com/strands-agents/sdk-python/blob/e600ff0e41e49d1d8b1ad29179bd98db6767de76/strands-py/src/strands/telemetry/tracer.py)).
- The Strands tracer doesn't read `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT`, so that standard switch doesn't silence it.
- Strands' memory events (`memory.query`, `memory.content`) aren't redacted by that setting. This matters only if the agent uses Strands memory.
- **ADOT sets `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT` to `true`** when `AGENT_OBSERVABILITY_ENABLED` is on, unless it is already set ([aws_opentelemetry_distro.py](https://github.com/aws-observability/aws-otel-python-instrumentation/blob/9527f0e69e72b19fb22093cb360f16728e748a99/aws-opentelemetry-distro/src/amazon/opentelemetry/distro/aws_opentelemetry_distro.py)).
- `AWS_GENAI_CONTENT_EXTRACTION_OPT_OUT` only chooses where content is stored, not whether it is captured.

Strands reads its setting once per process, when the tracer is created. It can't be switched per invocation.

### Ways to get content for eval runs only

| Route | Content goes to | Rule | Catch |
| --- | --- | --- | --- |
| **A. Run the agent in the eval process**, collect spans in memory, send them to `Evaluate` | The eval process and AgentCore only | Narrow exception for the eval process | Tests the agent code, not the deployed Runtime |
| **B. A separate eval runtime** with capture on and synthetic data | CloudWatch | Exception for that runtime | Needs Transaction Search, a second runtime, and the 2 to 5 minute wait |
| **C. The deployed agent returns its steps**; the eval builds spans from them | The response and AgentCore | Possibly none | Our own design. Undocumented; hand-built spans may be refused |
| **D. No content**: score the tool order only | Nowhere | None | Loses GoalSuccessRate and ToolSelectionAccuracy |

- Route A is the only one the SDK supports without CloudWatch. Its converter reads the older Strands event names, so `gen_ai_latest_experimental` must stay off ([strands_converter.py](https://github.com/aws/bedrock-agentcore-sdk-python/tree/f0390b993d9fa87c59ddede0f9515ed564faf0f1/src/bedrock_agentcore/evaluation/span_to_adot_serializer)).
- In route D, tool names aren't redacted, so the matchers should work, but the docs don't say so. Comparing two lists of tool names in our own code gives the same check with no API call.
- All current eval data is synthetic, which weakens the reason behind the rule for eval runs, not for the deployed agent.

The older `bedrock-agentcore-starter-toolkit` is marked deprecated in favour of the [AgentCore CLI](https://github.com/aws/agentcore-cli). The `bedrock-agentcore` SDK is not.

## Retrieve-only RAG evaluation jobs

### Dataset

JSONL in S3, at most 1,000 prompts, one turn per line ([format](https://docs.aws.amazon.com/bedrock/latest/userguide/knowledge-base-evaluation-prompt-retrieve.html)):

```json
{"conversationTurns": [{
  "prompt": {"content": [{"text": "question"}]},
  "referenceResponses": [{"content": [{"text": "expected answer"}]}],
  "output": {
    "knowledgeBaseIdentifier": "our-label",
    "retrievedResults": {"retrievalResults": [{"content": {"text": "passage"}}]}
  }
}]}
```

`output` is present only when we supply our own results. **They are accepted**: the job then uses `precomputedRagSourceConfig.retrieveSourceConfig` instead of `knowledgeBaseConfig.retrieveConfig` ([create a job](https://docs.aws.amazon.com/bedrock/latest/userguide/knowledge-base-evaluation-create-ro.html)).

| | Bedrock queries the Knowledge Base | We supply the results |
| --- | --- | --- |
| Tests | The Knowledge Base with the settings in the job | Exactly what our retrieval tool returned, filters included |
| Service role | Needs `bedrock:Retrieve` | Needs no Knowledge Base access |
| Aurora waking from pause | Happens inside the job | Our script can wait and retry |

### Metrics

Only two built-ins exist for retrieve-only jobs ([metrics](https://docs.aws.amazon.com/bedrock/latest/userguide/knowledge-base-evaluation-metrics.html)):

- `Builtin.ContextRelevance`: are the passages relevant to the question. No ground truth needed.
- `Builtin.ContextCoverage`: do the passages cover the expected answer. Needs `referenceResponses`, which is the expected **answer**, not the expected passages.

`referenceContexts` (expected passages) is accepted, but only custom metrics use it. "Did it find the right Policy section" would be a custom metric or our own check.

### Judge models in us-east-1

One judge per job. The [supported list](https://docs.aws.amazon.com/bedrock/latest/userguide/evaluation-kb.html) for RAG jobs includes the following, and their model cards show us-east-1:

| Judge | Id to use from us-east-1 | Input / output per 1M tokens |
| --- | --- | --- |
| [Nova Pro](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-nova-pro.html) | `amazon.nova-pro-v1:0`, in Region | $0.80 / $3.20 |
| [Claude Haiku 4.5](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-haiku-4-5.html) | `us.anthropic.claude-haiku-4-5-20251001-v1:0` | $1.10 / $5.50 |
| [Claude Sonnet 4.6](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-4-6.html) | `us.anthropic.claude-sonnet-4-6` | $3.30 / $16.50 |
| [Nova 2 Lite](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-nova-2-lite.html) | `us.amazon.nova-2-lite-v1:0` | $0.33 / $2.75 |

- Docs disagree on Nova 2 Lite: the RAG page lists it as a judge, its model card says "Model evaluation: No".
- Older Claude 3.x models, Opus 4.5 to 4.8, Sonnet 4.0, GPT-5.4 and 5.5, Llama 3.1 70B and Mistral Large are listed too. Their us-east-1 availability wasn't checked.
- Haiku 4.5's card says end of life no sooner than 2026-10-16, a date already past. It is still marked Active.

### Run time

No figure is documented. The job is asynchronous: poll `GetEvaluationJob` until `Completed`, `Failed` or `Stopped`. boto3 has no waiter for it (the botocore 1.45.10 waiter file for `bedrock` is empty). `eval.yml` has a 60-minute job limit and a one-hour role session, so one trial run should be timed before a gate depends on it.

## Judging answers we supply

There are two kinds of job, and the plan's three metrics are only all present in one of them.

| | Model evaluation, "judge job" | RAG job, retrieve-and-generate |
| --- | --- | --- |
| `Correctness` | Yes, `referenceResponse` optional | Yes |
| `Faithfulness` | Yes, but checked against the **prompt** | Yes, checked against the **retrieved passages** |
| `CitationPrecision` | **No** | Yes |
| Own answers | `modelResponses[]`, one per prompt | `output` per turn |
| Sources | [metrics](https://docs.aws.amazon.com/bedrock/latest/userguide/model-evaluation-metrics.html), [dataset](https://docs.aws.amazon.com/bedrock/latest/userguide/model-evaluation-prompt-datasets-judge.html) | [metrics](https://docs.aws.amazon.com/bedrock/latest/userguide/knowledge-base-evaluation-metrics.html), [dataset](https://docs.aws.amazon.com/bedrock/latest/userguide/knowledge-base-evaluation-prompt-retrieve-generate.html) |

So the match for the plan is **one retrieve-and-generate RAG job** with `precomputedRagSourceConfig.retrieveAndGenerateSourceConfig` ([create a job](https://docs.aws.amazon.com/bedrock/latest/userguide/knowledge-base-evaluation-create-randg.html)). Each turn carries:

- `output.text`: the answer.
- `output.retrievedPassages.retrievalResults[]`: the passages the agent saw.
- `output.citations[]`: for each cited part of the answer, its text, its start and end position, and the passages it cites.

Things to know:

- The `citations` field is described in the [launch blog](https://aws.amazon.com/blogs/machine-learning/evaluate-models-or-rag-systems-using-amazon-bedrock-evaluations-now-generally-available/), which says the citation metrics use it. The user guide's dataset example omits it.
- The boto3 description of `metricNames` omits the citation metrics. The user guide's example request includes them.
- A Settlement Recommendation is structured data. It has to be rendered as text, with a position for every citation, before this job can judge it.
- Faithfulness looks at retrieved passages. Facts taken from the Claim rather than the Policy would look unsupported unless they are supplied as passages too.
- Retrieve-only and retrieve-and-generate are separate jobs, so a full run has two jobs. They can run at the same time; the concurrent-job quota wasn't found.

## Cost per run

**Prices.** AgentCore: $0.50 per 1,000 evaluation tasks, plus $0.20 per 1M input and $1.00 per 1M output tokens for built-ins ([pricing](https://aws.amazon.com/bedrock/agentcore/pricing/)). Bedrock jobs: no job fee, only the judge's on-demand tokens ([pricing](https://aws.amazon.com/bedrock/pricing/)). Token prices are from the public us-east-1 price lists ([Bedrock](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonBedrock/current/us-east-1/index.json), [third-party models](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonBedrockFoundationModels/current/us-east-1/index.json)).

**Assumptions, not measurements:**

- AgentCore: 10 sessions, 5 tool calls each, three evaluators (GoalSuccessRate, ToolSelectionAccuracy, one matcher). 60 LLM judgements at 12,000 input tokens (AWS's pricing example) to 22,000 ([seen in an AWS blog](https://aws.amazon.com/blogs/machine-learning/building-a-scalable-evaluation-framework-for-intelligent-document-processing-with-amazon-bedrock-agentcore/)), and 150 to 500 output.
- Retrieval: 30 questions, 2 metrics, one judge call each, 2,500 tokens in and 500 out.
- Answers: 10 answers, 3 metrics, one judge call each, 4,000 in and 500 out.

| Part | Nova Pro | Haiku 4.5 | Sonnet 4.6 |
| --- | --- | --- | --- |
| AgentCore (own judge) | $0.17 to $0.31 | $0.17 to $0.31 | $0.17 to $0.31 |
| Retrieval job | $0.22 | $0.33 | $0.99 |
| Answers job | $0.14 | $0.21 | $0.64 |
| **Total** | **$0.53 to $0.67** | **$0.71 to $0.85** | **$1.80 to $1.94** |

Not included: the agent's own model calls, Knowledge Base queries, Aurora, S3 and CloudWatch. The number of judge calls Bedrock makes per metric isn't documented, so the first real run should replace these numbers. The plan's "under $1 each" holds for every part on its own, but only just for the Sonnet retrieval job.

## Permissions for a call-only CI role

The CI test-runner role (`ci_test_runner` in `infra/stacks/bootstrap/ci_policies.tf`) can already read and write `test-runs/*` in the project's buckets. If job input and output live there, it needs no new S3 rights.

| New permission | Resource | When |
| --- | --- | --- |
| `bedrock-agentcore:Evaluate` | AWS's sample uses `*`; built-in ids are `arn:aws:bedrock-agentcore:::evaluator/Builtin.*` | Always |
| `bedrock-agentcore:InvokeAgentRuntime` | The project's runtime and its endpoint | If the eval calls the deployed agent |
| `bedrock:InvokeModel*`, plus what the agent's tools call | The agent's model | Route A, where the agent runs in CI |
| `logs:StartQuery`, `logs:GetQueryResults` | The runtime's log group | Route B |
| `bedrock-agentcore:GetEvaluator` | Evaluators | Only with the SDK's `EvaluationClient` |
| `bedrock:Retrieve` | The Knowledge Base | If the eval script retrieves for itself |
| `bedrock:CreateEvaluationJob`, `GetEvaluationJob`, `StopEvaluationJob` | Models for Create, `evaluation-job/*` for Get and Stop | Bedrock jobs |
| `iam:PassRole`, limited to `bedrock.amazonaws.com` | The one evaluation service role | Bedrock jobs |

Sources: [AgentCore evaluation prerequisites](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/evaluations-prerequisites.html), [AgentCore actions](https://docs.aws.amazon.com/service-authorization/latest/reference/list_amazonbedrockagentcore.html), [Bedrock actions](https://docs.aws.amazon.com/service-authorization/latest/reference/list_amazonbedrock.html), [PassRole](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_use_passrole.html), and the SDK's [client.py](https://github.com/aws/bedrock-agentcore-sdk-python/blob/f0390b993d9fa87c59ddede0f9515ed564faf0f1/src/bedrock_agentcore/evaluation/client.py).

- `EvaluationClient` hides a missing `GetEvaluator` permission: it logs a warning and treats every evaluator as session-level, which is wrong for ToolSelectionAccuracy.
- On-demand AgentCore evaluation needs no service role.
- Bedrock jobs do need one, created by `apply` and not by CI. It trusts `bedrock.amazonaws.com`, limited to our account and `evaluation-job/*`. It reads the input, writes the output, invokes the judge, and calls `bedrock:Retrieve` only if Bedrock queries the Knowledge Base ([service role](https://docs.aws.amazon.com/bedrock/latest/userguide/rag-eval-service-roles.html)).
- Start jobs from the eval script, not from OpenTofu. `aws_bedrock_evaluation_job` exists, but Bedrock can't delete a job, so destroying it only stops it ([provider docs](https://github.com/hashicorp/terraform-provider-aws/blob/v6.75.0/website/docs/r/bedrock_evaluation_job.html.markdown)).

## Left to later tickets

For [#164](https://github.com/hslev/aip-c01-capstone/issues/164):

1. Which content route: A, B, C or D, and how the exception to `telemetry-content-off` is worded.
2. If A: is it acceptable that the evals don't exercise the deployed Runtime?
3. Is the retrieve-and-generate RAG job accepted in place of the plan's "judge job", or is citation checking done by our own code?
4. How a Settlement Recommendation becomes answer text with citation positions, and which Claim facts count as passages.
5. The judge model, and whether CI waits for the Bedrock jobs or collects results later.

For others:

- [#156](https://github.com/hslev/aip-c01-capstone/issues/156): does Bedrock query the Knowledge Base, or do we supply the results?
- [#157](https://github.com/hslev/aip-c01-capstone/issues/157): switch content off explicitly in both Strands and ADOT, and decide whether Transaction Search is wanted for its own sake.
- [#163](https://github.com/hslev/aip-c01-capstone/issues/163): golden cases need an expected tool order, assertions, and an expected answer per Policy question.

## Not verified

Only a trial call can settle these:

- Whether `Evaluate` works with Transaction Search off.
- Whether the trajectory matchers accept redacted spans, and whether hand-built spans are accepted.
- How long a Bedrock evaluation job takes, and how many judge calls and tokens it uses per metric.
- Whether Nova 2 Lite works as a RAG judge.
- Whether `Evaluate` can be limited to the built-in evaluator ARNs, and which resource `CreateEvaluationJob` accepts. The service reference lists models and prompt routers, so the judge model's ARN is the likely one.
- That redaction in Strands plus the ADOT switch leaves no content anywhere in the runtime's logs. Other instrumentations weren't read.

Looked for and not found: a concurrent-job quota for Bedrock evaluations.
