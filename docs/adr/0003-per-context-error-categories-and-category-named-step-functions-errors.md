---
name: per-context-error-categories-and-category-named-step-functions-errors
description: Read before raising, catching or mapping an error, or writing a Step Functions Retry/Catch.
type: backend
kind: rule
scope: [backend/*/*, infra/stacks/*]
---

# Per-context error-category hierarchy, with Step Functions errors named by category

## Context

Failures cross four kinds of boundary: HTTP responses, Step Functions `Retry`/`Catch`, Strands tools reporting back to the model, and logs. Each boundary needs to know *what the failure means to the caller* (retry, give up, fix the input), not which library raised it. Matching on raw botocore codes or on one-off exception names would couple state machines and the API to implementation details, and every new error would mean editing a state machine. There is no shared kernel between contexts (ADR 0001), so the hierarchy can't live in one shared package. Decided in [#31](https://github.com/hslev/aws-learning-journey/issues/31).

## Decision

- Exceptions, not Result values. Expected business outcomes (a claim is denied, needs review, a Guardrail intervenes, a model abstains) are return values, never exceptions.
- Each context declares its own copy of one hierarchy:

  ```
  <Context>Error
  ├── InvalidInput(ValueError)
  ├── NotFound(LookupError)
  ├── Conflict
  ├── Forbidden(PermissionError)
  └── UpstreamError                 # a dependency itself failed
      ├── Unavailable               # transient → retry
      └── UpstreamFailed            # permanent → no retry
  ```

- Every concrete error is a leaf that subclasses exactly one category. Leaves never subclass leaves, and a bare category is never raised.
- Failures are classified by meaning. A dependency that correctly answers "no" maps to the matching category (`NoSuchKey` → a `NotFound` leaf). Only a failure of the dependency itself becomes an `UpstreamError` leaf, which carries `dependency` and the original exception.
- Entrypoints map categories. The API maps `InvalidInput`→422, `NotFound`→404, `Conflict`→409, `Forbidden`→403, `Unavailable`→503, `UpstreamFailed`→502 and anything else→500. Strands tools return structured error results.
- **Step Functions task Lambdas** re-raise each error, through a `capstone_platform` helper, as an exception named after its **category**. State machines `Retry` on `Unavailable` and `Catch` `UpstreamFailed` (for example into human review). The leaf name goes into `Cause`.

## Rules

- `outcomes-are-values`
- `error-category-hierarchy`
- `error-category-names`
- `classify-by-meaning`
- `errors-live-with-interface`
- `translate-errors-once`
- `except-exception-in-entrypoints`
- `step-functions-category-errors`
- `tools-return-expected-failures`
- `errors-are-kw-only-dataclasses`

## Considered Options

- **Result values (a Result library):** fights Python idioms and every third-party library, and still needs exceptions at the edges.
- **One shared hierarchy in `capstone_platform`:** a shared kernel by another name, and `capstone_platform` holds no domain terms.
- **State machines matching on leaf names:** every new leaf would mean editing ASL, and leaf names would leak across the boundary.

## Consequences

- State machines and API mappings depend only on six stable names. Adding a leaf changes no ASL.
- Each context repeats the small hierarchy. We accept that duplication in exchange for context independence.
- Adapters must translate every expected `ClientError` code, because raw botocore exceptions never reach `application`.
