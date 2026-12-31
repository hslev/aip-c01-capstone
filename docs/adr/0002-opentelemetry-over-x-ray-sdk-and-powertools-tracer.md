---
name: opentelemetry-over-x-ray-sdk-and-powertools-tracer
description: Read before adding tracing, spans or telemetry config to a Lambda, adapter or agent.
type: backend
kind: choice
scope: [backend/*/*, infra/stacks/foundation/traces.tf]
---

# Tracing with OpenTelemetry, not the X-Ray SDK or Powertools Tracer

## Context

Our Python code is async-first: adapters fan out boto3 calls through `asyncio.to_thread` inside `TaskGroup`s. Traces must follow a claim across Lambdas, Step Functions, Strands agents and AgentCore. The usual Lambda choice, Powertools Tracer, wraps the AWS X-Ray SDK. The X-Ray SDK and daemon have been in maintenance mode since 2026-02-25, and AWS recommends OpenTelemetry (ADOT) instead. Strands and AgentCore already emit OpenTelemetry spans. Powertools has an open request for OTel support in Tracer but no release. Decided in [#31](https://github.com/hslev/aws-learning-journey/issues/31).

## Decision

- Tracing uses OpenTelemetry. Our code depends only on `opentelemetry-api`, and spans are created in `capstone_platform` and in adapters.
- Lambdas use the AWS Lambda Layer for OpenTelemetry with `OTEL_AWS_APPLICATION_SIGNALS_ENABLED=false` (tracing only). It is built into the `python-lambda` module and on by default; only `cost-guard` opts out, so the kill switch never depends on a layer.
- Powertools Tracer and `aws-xray-sdk` are banned through Ruff `TID251`.
- Powertools stays for the API resolver, Parameters, Batch, Idempotency and Metrics (`capstone_platform.Metrics`, which writes CloudWatch's embedded format to stdout). Not for Logger: it formats only its own records, while our logging setup (`capstone_platform.configure_logging`) puts every logger of the process, libraries included, through one allowlist.
- Transaction Search is on for the account, because AgentCore's trace delivery needs it: X-Ray writes every span to the CloudWatch log group `aws/spans`, which keeps them for 30 days. X-Ray indexing is set to 100%, so traces stay findable by `claim_id`. Both are in the `foundation` stack.
- GenAI content capture stays off in OTel, Strands and AgentCore telemetry (`telemetry-content-off` in `backend/CODING_STANDARDS.md`).

## Considered Options

- **Powertools Tracer:** the idiomatic Lambda choice, but it is built on the maintenance-mode X-Ray SDK, and propagating its context across `to_thread` and task groups is awkward.
- **X-Ray SDK directly:** in maintenance mode, and it would add a second trace model next to the OTel spans that Strands and AgentCore emit.

## Consequences

- One trace model end to end, which isn't one trace: an API request and a pipeline run are separate traces, because a run starts from an uploaded object and can wait days for a person. Both carry `claim_id` and `upload_id` as X-Ray annotations (`capstone_platform.annotate`), so one search finds them all.
- API Gateway's own X-Ray segments stay off: they hold the real URL and the client's address. A request's trace starts at the Lambda.
- The layer's spans can hold a query string or an exception's text. The `python-lambda` module sets the layer's redaction list and `capstone_platform.configure_tracing` keeps exception messages out, so a new layer version needs a look at what its spans hold.
- Transaction Search is one switch per account and Region, so it moved the traces of every existing Lambda too, not only the agents'. Indexing is billed per span ($0.75 per million); AWS's default of 1% is free, but would hide 99 of 100 traces from a search by `claim_id`.
- The OTel layer makes cold starts slower. We accept that for a demo-scale app.

## Revisit when

- Powertools Tracer ships OpenTelemetry support → reconsider Tracer for its decorator ergonomics, on the same OTel trace model; until then the `TID251` ban stays.
- The AWS Lambda Layer for OpenTelemetry stops being maintained, or its cold-start cost matters beyond demo scale → instrument with the OpenTelemetry SDK directly, still exporting to X-Ray through ADOT.
