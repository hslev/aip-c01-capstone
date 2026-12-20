---
name: guardrails-on-document-derived-text-with-a-switch
description: Read before adding or changing a Bedrock or Strands model call, or its Guardrail settings.
type: backend
kind: rule
scope: [backend/*/*]
---

# Guardrails on document-derived text, with a measured switch

## Context

Claimant documents are attacker-controlled. Text extracted from them flows into the agent that drafts the Settlement Recommendation, so indirect prompt injection is a real path into the system. Passing document text as delimited *data* rather than as instructions helps, but it is not enough on its own. Output-side Guardrail policies (PII masking, contextual grounding) also apply wherever the input came from. Guarding RAG and document inputs against indirect injection is an AIP-C01 skill this project exists to practise. On the other side, Guardrails are billed per 1,000-character text unit per policy, and documents are long, so guarding them adds cost and latency against a $30/month budget. Decided in [#32](https://github.com/hslev/aws-learning-journey/issues/32).

## Decision

- Every Bedrock or Strands model call that carries user input or document-derived text goes through a Guardrail. The model adapter requires the context's Guardrail ID and version as settings with no default.
- A call without a Guardrail is allowed only for pure internal transforms with no user or document text, and it carries a comment saying why.
- There are two call sites. Each has a `guardrail: on | off` setting, delivered as an AppConfig flag and shown in the dev QA panel:
  - **document-derived:** extraction and summarisation over document text;
  - **user-input:** agent prompts and text-to-SQL questions.
- Both default to `on`. Only **document-derived** can be switched `off`. User-input calls always carry a Guardrail, because the Refusal matrix eval depends on it.
- "Off" is an explicit value, never a missing ID. While it is off, each call emits a `guardrail_bypassed` metric and log field.
- Evals run the document-derived path both ways, so the cost/quality trade-off is measured, not guessed.

## Rules

- `guardrail-every-model-call`
- `guardrail-switch`
- `documents-are-data`

## Considered Options

- **Guardrails on user input only:** the cheapest option, but it leaves the indirect-injection path through documents open and skips an exam skill.
- **Guardrails always on, no switch:** the safest option, but the document cost could be neither measured nor shed if it threatens the budget.

## Consequences

- The default is the safe configuration, and turning it off shows up in metrics, logs and the QA panel.
- A misconfigured deployable fails at startup instead of silently calling models without a Guardrail.
- Evals pay for running the document-derived path twice.
