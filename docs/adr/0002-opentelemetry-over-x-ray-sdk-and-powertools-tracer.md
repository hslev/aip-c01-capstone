---
name: opentelemetry-over-x-ray-sdk-and-powertools-tracer
description: Read before adding tracing, spans or telemetry config to a Lambda, adapter or agent.
type: backend
kind: choice
scope: [backend/*/*]
---

# Tracing with OpenTelemetry, not the X-Ray SDK or Powertools Tracer

## Context

Our Python code is async-first: adapters fan out boto3 calls through `asyncio.to_thread` inside `TaskGroup`s. Traces must follow a claim across Lambdas, Step Functions, Strands agents and AgentCore. The usual Lambda choice, Powertools Tracer, wraps the AWS X-Ray SDK. The X-Ray SDK and daemon have been in maintenance mode since 2026-02-25, and AWS recommends OpenTelemetry (ADOT) instead. Strands and AgentCore already emit OpenTelemetry spans. Powertools has an open request for OTel support in Tracer but no release. Decided in [#31](https://github.com/hslev/aws-learning-journey/issues/31).

## Decision

- Tracing uses OpenTelemetry. Our code depends only on `opentelemetry-api`, and spans are created in `capstone_platform` and in adapters.
- Lambdas use the AWS Lambda Layer for OpenTelemetry with `OTEL_AWS_APPLICATION_SIGNALS_ENABLED=false` (tracing only).
- Powertools Tracer and `aws-xray-sdk` are banned through Ruff `TID251`.
- Powertools stays for the API resolver, Parameters, Batch and Idempotency. Not for Logger: it formats only its own records, while our logging setup (`capstone_platform.configure_logging`) puts every logger of the process, libraries included, through one allowlist.
- GenAI content capture stays off in OTel, Strands and AgentCore telemetry (`telemetry-content-off` in `backend/CODING_STANDARDS.md`).

## Considered Options

- **Powertools Tracer:** the idiomatic Lambda choice, but it is built on the maintenance-mode X-Ray SDK, and propagating its context across `to_thread` and task groups is awkward.
- **X-Ray SDK directly:** in maintenance mode, and it would add a second trace model next to the OTel spans that Strands and AgentCore emit.

## Consequences

- One trace model end to end, from the API through task Lambdas to the agent.
- The OTel layer makes cold starts slower. We accept that for a demo-scale app.

## Revisit when

- Powertools Tracer ships OpenTelemetry support → reconsider Tracer for its decorator ergonomics, on the same OTel trace model; until then the `TID251` ban stays.
- The AWS Lambda Layer for OpenTelemetry stops being maintained, or its cold-start cost matters beyond demo scale → instrument with the OpenTelemetry SDK directly, still exporting to X-Ray through ADOT.
