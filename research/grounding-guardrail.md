# The grounding guardrail with structured, cited output

Research for [#152](https://github.com/hslev/aip-c01-capstone/issues/152), read on 2026-12-29.
Sources are AWS and Anthropic documentation and the Strands Agents source at `python/v1.71.0`.
Nothing was run: no AWS resource was created or called. Claims marked **Inference** are my reading
of those sources, and claims marked **Undocumented** need a trial.

## Short answer

- **A guardrail set on the model call does not see tool traffic.** Converse skips tool results, tool
  definitions and the model's tool-call arguments, for every filter. Policy clauses that arrive as
  tool results, and a recommendation returned as a Strands structured-output tool call, both pass
  unchecked.
- **The route that fits is a separate `ApplyGuardrail` call after the agent finishes.** Send the
  retrieved clauses as `grounding_source`, a short `query`, and the recommendation's prose as the
  content to guard, with `source=OUTPUT`. It needs no model call and does not care how the clauses
  reached the agent.
- **Grounding gives one score for the whole text against all the clauses together.** It does not say
  which clause supports which item, so it does not replace a citation check.
- **AWS documents nothing about JSON, bare numbers or short labels.** The supported uses are
  summarisation, paraphrasing and question answering, so check the reasons, not the raw object.
- **Native citations cannot be combined with JSON output.** The request fails with a 400. Clause ids
  as schema fields, checked by code, are the way to get both from one call.
- **Cost is small.** One grounding check is about $0.0025, and a full set of checks is around one
  cent per recommendation under the assumptions below.

## 1. Passing source, query and content

| Route | Source and query | Content checked | Clauses as tool results? |
| --- | --- | --- | --- |
| Converse | `guardContent.text` blocks with `qualifiers` `grounding_source` and `query` | The model's response text | No |
| Strands `BedrockModel` | The same blocks, put in the user message by our code | The model's response text | No |
| `ApplyGuardrail` | `content[].text` blocks with the same qualifiers | A further block, unqualified or `guard_content` | Yes, our code copies them in |

**Converse.** Contextual grounding runs on the output only, never on the prompt
([grounding check][grounding]). With tools in use, the guardrail does not evaluate `toolResult`,
the tool `description` and `inputSchema`, or `toolUse.input` ([Converse and guardrails][converse]).
A tool result can hold text, JSON, documents, images, video or search results, but no `guardContent`
([ToolResultContentBlock][toolresult]). A clause therefore cannot be tagged as a grounding source
where it arrives.

Inline grounding is only possible if the clauses are retrieved before the model call and placed in
the user message, and the answer comes back as text.

**Strands.** `guardrail_id` and `guardrail_version` become `guardrailConfig` on every model call in
the agent loop. A `guardContent` block with qualifiers passes through unchanged, but no setting adds
qualifiers. `guardrail_latest_message=True` wraps the last user text or image without qualifiers
and never wraps a tool result ([bedrock.py][strands-bedrock]).

Structured output changes what is checked. Strands offers the Pydantic model as a tool, so the
answer normally arrives as `toolUse.input` ([structured output behaviour][strands-so]), which the
guardrail skips. Sonnet 5.6 rejects a forced tool choice ([model card][sonnet]), and Strands
records that ([model-info.json][strands-info]). If the model ends with text instead, Strands
retries with native JSON output, and the answer arrives as `text`, which the guardrail does check.
**Inference:** the same agent can return its answer by a checked or an unchecked route from one run
to the next.

**ApplyGuardrail.** This call evaluates any text, without a model
([independent API][apply]). `outputScope=FULL` also returns results that did not trigger, including
scores ([API reference][apply-ref]). In Strands it can run in our code after the agent returns, or
in a hook. The [Strands sample hook][strands-guard] joins only `text` blocks, so it also misses tool
results and structured output.

A block qualified only as `grounding_source` or `query` is skipped by every other policy. Add
`guard_content` to have it screened as well ([grounding check][grounding]).

## 2. What grounding checks well or badly

**Supported uses.** Summarisation, paraphrasing and question answering. The Standard tier adds
reasoning and conversational responses. The Classic tier is strict: a reasonable inference that the
source does not state lowers the score ([grounding check][grounding]). A coverage reason applies a
clause to an item, which is an inference, so the tier matters here.

| Property | Value |
| --- | --- |
| Grounding source | 100,000 characters at most |
| Query | 1,000 characters at most |
| Response | 5,000 characters at most |
| Threshold | 0 to 0.99, separately for grounding and relevance; blocks below it |
| Action | `BLOCK`, or `NONE` to only report |
| Suggested start | 0.7 for reasoning or conversational text on the Standard tier |

All values are from the [grounding check][grounding] page.

**Languages.** English is "optimized and supported" on both tiers. Classic covers English, French
and Spanish; Standard covers many more ([languages][languages]). Standard needs cross-Region
inference on the guardrail and is available in us-east-1 ([tiers][tiers]).

**Known weak points, documented:**

- Several source blocks are combined and scored together, so there is no result per clause.
- Relevance passes for the whole response if any one chunk is relevant.
- The same response can score differently on each tier, so thresholds do not transfer.
- `UpdateGuardrail` without a tier setting puts the check back on Classic.

These are also from the [grounding check][grounding] page. AWS updates the underlying models
automatically ([how guardrails work][how]). **Inference:** scores can drift with no change on our
side.

**JSON, numbers, short classifications: undocumented.** AWS's examples are sentences, some with fees
and rates in them. The pages read do not say how a JSON object, a sum or a label such as `covered`
scores.

**Inference:** a bare label or amount carries no claim that can be traced to a clause, and an amount
taken from the Proof of Loss is not in the Policy clauses, so it may count as new information. A
sentence per item ("Excluded, because clause X says...") is closer to the documented use. Arithmetic
belongs in code.

## 3. Prompt attacks and sensitive information

**Tool results are skipped by both filters.** The [prompt-attack page][attack] says so directly. The
[sensitive-information page][pii] adds that PII in tool results, tool definitions and tool-call
arguments is neither blocked nor masked.

**Document-derived text depends on where it is placed:**

| Placement | Screened by the model-call guardrail? |
| --- | --- |
| Plain `text` in a user message, no `guardContent` anywhere | Yes |
| Inside `guardContent` | Yes |
| Plain `text` when another block uses `guardContent` | Documented as skipped, but see below |
| System prompt | Only inside `guardContent` |
| Tool result | No |

Source: [Converse and guardrails][converse]. That page contradicts itself on the third row: it says
only `guardContent` is evaluated, then says of an example with grounding tags that untagged text may
still be evaluated. **Needs a trial.**

**What tagging changes.** It separates untrusted text from our own instructions, so the
prompt-attack filter judges only the untrusted part ([prompt attacks][attack]). The XML tags in the
docs are for `InvokeModel` only; Converse uses `guardContent` ([input tags][tags]).

**Ways to screen tool traffic:**

1. Call `ApplyGuardrail` with `source=INPUT` on the text before it enters the agent. AWS recommends
   this for tool input and output in its [indirect prompt injection post][indirect], which is
   written about Bedrock Agents.
2. Call `InvokeGuardrailChecks`, which needs no guardrail resource and returns scores for content,
   prompt attack and PII. AWS shows it on [tool output][checks]. It has no grounding check.
3. Put a guardrail condition in an AgentCore Gateway policy. It can refuse a call, suppress a tool's
   response, or mask PII in it, outside the agent's code. It covers content, prompt attack and PII,
   not grounding. It is available in us-east-1 and fails closed
   ([guardrails in policies][agentcore]).

**False positives.** The PII types include `ADDRESS`, `AGE` and `NAME`, and the filter works better
with surrounding context than on single words ([sensitive information][pii]). **Inference:** item
ages and the insured address may be flagged in claim data. This needs a trial.

## 4. What an intervention looks like

| Route | Signal | Text |
| --- | --- | --- |
| Converse | `stopReason: guardrail_intervened` | The configured blocked message |
| ConverseStream | The same stop reason; trace in the metadata event | Depends on stream mode |
| Strands | `result.stop_reason == "guardrail_intervened"`, no exception | The blocked message |
| `ApplyGuardrail` | HTTP 200, `action: GUARDRAIL_INTERVENED`, scores in `assessments` | `outputs` |

**Masking looks like blocking.** Converse returns the same stop reason when it only masks PII. The
trace is what tells them apart: `ANONYMIZED` or `BLOCKED` ([Converse and guardrails][converse]).

**The trace is sensitive.** It holds the unmasked matches and the model's original output, and AWS
says not to log it ([Converse and guardrails][converse]). That bears on our `telemetry-content-off`
rule, and Strands turns the trace on by default ([bedrock.py][strands-bedrock]).

**Streaming.** The default synchronous mode holds chunks back until they are scanned. Asynchronous
mode sends them at once, can show unsafe text before the scan ends, and does not mask
([streaming][streaming]). An irrelevant response may be marked only after it has all been streamed
([grounding check][grounding]).

**Strands history.** After a blocked input, Strands replaces the user message with "[User input
redacted.]" by default; output redaction is off by default ([bedrock.py][strands-bedrock]).
**Inference, from source:**

- The loop only pursues structured output after `end_turn` ([event_loop.py][strands-loop]), so an
  intervention ends the run without a structured result, even if it only masked something.
- Sonnet 5.6 ties its thinking blocks to the conversation before them, and editing earlier turns can
  give a 400 ([model card][sonnet]). Reusing a redacted conversation may hit that. A fresh run for
  each recommendation avoids it.

**Cost of a block.** A blocked input is charged for the guardrail but not the model. A blocked
output is charged for both ([how guardrails work][how]).

## 5. Citations with structured output and tools

| Combination | Works? |
| --- | --- |
| Citations and JSON output format | No, 400 error ([Bedrock][so], [Anthropic][citations]) |
| Citations and tools | Yes: a tool can return `search_result` blocks that Claude cites ([search results][search]) |
| Citations and strict tools | Unclear, see below |
| JSON output format and strict tools | Yes ([Bedrock][so]) |

**Bedrock's citations are the model's citations.** Converse exposes them with a `citations` setting
on documents and search results ([CitationsConfig][citconfig]). Strands passes those blocks through
([bedrock.py][strands-bedrock]).

**Strict tools.** Anthropic lists citations as incompatible with JSON outputs and does not list
strict tools ([structured outputs][anthropic-so]). The Bedrock page says "structured outputs",
which there covers both. Either way, citations attach to text blocks. **Inference:** a recommendation
returned as tool arguments would carry none.

**Strands makes this fragile.** Its fallback for Sonnet 5.6 is native JSON output, so an agent with
citations switched on would hit the 400 on that retry (**inference, from source**).

**Ways to have both:**

1. **Clause ids as schema fields.** Each item names the clause ids it relies on, and code checks that
   each id was retrieved in this run. A quote field can be checked by string match. This proves the
   clause exists, not that it supports the item.
2. **Cited text parsed into fields.** Anthropic's documented pattern asks for one `field: value` line
   per field. The API guarantees neither a value nor a citation for each field
   ([citations][citations]).
3. **Two calls.** One writes cited prose, the next turns it into JSON. It costs a second model call,
   and the ids can be lost between the two.

`search_result` settings are all or nothing: every one in a request has citations on, or none does
([search results][search]). The Converse [SearchResultBlock][searchblock] page names only older
Claude models, while Anthropic says every model on Bedrock is supported. **Needs a trial** if used.

## 6. Cost

Prices per 1,000 text units, the same on both tiers ([Bedrock pricing][pricing]). A text unit is up
to 1,000 characters.

| Policy | Price |
| --- | --- |
| Content filters, including prompt attack | $0.15 |
| Denied topics | $0.15 |
| Sensitive information (PII types) | $0.10 |
| Sensitive information (regex), word filters | Free |
| Contextual grounding | $0.10 |

Grounding is charged on source, query and response together. All content-filter categories count as
one ([code-generation post][codegen]).

**One recommendation, with assumed sizes:** 20,000 characters of clauses, a 500-character query,
ten items with 400 characters of reasoning each, and 3,000 characters of claim data.

| Check | Units | Cost |
| --- | --- | --- |
| Grounding, whole recommendation once | 25 | $0.0025 |
| Grounding per item, against all clauses | 10 x 21 = 210 | $0.0210 |
| Grounding per item, against its cited clause (3,000 characters) | 10 x 4 = 40 | $0.0040 |
| Screening claim data once: content, topics, PII | 3 each | $0.0012 |
| Model-call guardrail: 2,000 characters of prompt over 5 loop turns, same three policies | 10 each | $0.0040 |

With one whole-recommendation check the total is about **$0.008**, or $8 per 1,000 recommendations.
Checking each item against all clauses brings it to about $0.026. The model-call row recurs because
Strands sends the guardrail on every turn; the guardrail's charge on response text is left out.

**Quota.** An AWS post gives a default of 25 text units a second for `ApplyGuardrail`
([long-context post][long]). It is an older post, so check the current value in Service Quotas. The
whole-recommendation check above uses all 25, and parallel per-item checks would exceed it.

## Only a trial can answer

1. How grounding scores a JSON object, amounts, and short labels, compared with a sentence per item.
2. Whether a correct coverage reason scores above 0.7 on the Standard tier, and a wrong one below.
3. What happens above the size limits: an error, or a partial check.
4. Whether untagged text is evaluated when other blocks use `guardContent`.
5. Whether inline grounding does anything on turns that end in a tool call.
6. Whether citations and strict tools fail together on Bedrock.
7. How often item ages, addresses and names trigger the PII filter.
8. The latency each check adds. No figure was found.

## What later tickets must decide

For [#158](https://github.com/hslev/aip-c01-capstone/issues/158) unless noted:

- **What is grounded:** the whole recommendation once, each item against all clauses, or each item
  against its cited clause.
- **Block or report:** what the Adjuster sees when the score is low, and the thresholds and tier.
- **Where tool traffic is screened:** in our code before the agent, in a Strands hook, or at the
  Gateway. The last also touches the agent's tool design.
- **How the switch applies:** ADR 0004 has a switchable document-derived call site and an always-on
  user-input one. The agent's run mixes both, and the grounding check is neither.
- **How citations are proved:** ids checked by code, quotes checked by string match, or native
  citations with the structured-output cost above.
- **What the trace may leave behind,** given `telemetry-content-off`.

**Suggested documentation change, not made here:** ADR 0004 and the `guardrail-every-model-call` rule
treat a guardrail on the call as covering the text. For an agent with tools that is not true. Both
could say that tool results and structured output need their own `ApplyGuardrail` call or equivalent.

[grounding]: https://docs.aws.amazon.com/bedrock/latest/userguide/guardrails-contextual-grounding-check.html
[converse]: https://docs.aws.amazon.com/bedrock/latest/userguide/guardrails-use-converse-api.html
[toolresult]: https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_ToolResultContentBlock.html
[apply]: https://docs.aws.amazon.com/bedrock/latest/userguide/guardrails-use-independent-api.html
[apply-ref]: https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_ApplyGuardrail.html
[attack]: https://docs.aws.amazon.com/bedrock/latest/userguide/guardrails-prompt-attack.html
[tags]: https://docs.aws.amazon.com/bedrock/latest/userguide/guardrails-tagging.html
[pii]: https://docs.aws.amazon.com/bedrock/latest/userguide/guardrails-sensitive-filters.html
[streaming]: https://docs.aws.amazon.com/bedrock/latest/userguide/guardrails-streaming.html
[tiers]: https://docs.aws.amazon.com/bedrock/latest/userguide/guardrails-tiers.html
[languages]: https://docs.aws.amazon.com/bedrock/latest/userguide/guardrails-supported-languages.html
[how]: https://docs.aws.amazon.com/bedrock/latest/userguide/guardrails-how.html
[so]: https://docs.aws.amazon.com/bedrock/latest/userguide/structured-output.html
[sonnet]: https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-5-6.html
[citconfig]: https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_CitationsConfig.html
[searchblock]: https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_SearchResultBlock.html
[pricing]: https://aws.amazon.com/bedrock/pricing/
[codegen]: https://aws.amazon.com/blogs/machine-learning/best-practices-for-applying-amazon-bedrock-guardrails-to-code-generation-workflows/
[long]: https://aws.amazon.com/blogs/machine-learning/use-the-applyguardrail-api-with-long-context-inputs-and-streaming-outputs-in-amazon-bedrock/
[indirect]: https://aws.amazon.com/blogs/machine-learning/securing-amazon-bedrock-agents-a-guide-to-safeguarding-against-indirect-prompt-injections/
[checks]: https://aws.amazon.com/blogs/machine-learning/safeguard-your-agentic-ai-applications-with-the-amazon-bedrock-guardrails-invokeguardrailchecks-api/
[agentcore]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/policy-guardrails-in-policies.html
[citations]: https://platform.claude.com/docs/en/build-with-claude/citations
[search]: https://platform.claude.com/docs/en/build-with-claude/search-results
[anthropic-so]: https://platform.claude.com/docs/en/build-with-claude/structured-outputs
[strands-bedrock]: https://github.com/strands-agents/harness-sdk/blob/python/v1.71.0/strands-py/src/strands/models/bedrock.py
[strands-loop]: https://github.com/strands-agents/harness-sdk/blob/python/v1.71.0/strands-py/src/strands/event_loop/event_loop.py
[strands-info]: https://github.com/strands-agents/harness-sdk/blob/python/v1.71.0/shared/model-info.json
[strands-so]: https://strandsagents.com/docs/user-guide/sdk/agents/structured-output-behavior/index.md
[strands-guard]: https://strandsagents.com/docs/user-guide/sdk/safety-security/guardrails/index.md
