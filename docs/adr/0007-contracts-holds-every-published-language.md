---
name: contracts-holds-every-published-language
description: Read before adding a public HTTP API or an event, changing an API model, or putting anything else in backend/shared/contracts.
type: backend
kind: rule
scope: [backend/shared/contracts, backend/claims-handling/api, frontend/api-client]
---

# `contracts` holds every published language, public HTTP APIs included

## Context

`contracts` began as the home of cross-context events only, on the grounds that an API's models belong to the deployable that serves them. Then the first public HTTP API arrived, and four parties read its shape: the resolver that validates requests, API Gateway, the web client's generated Zod schemas, and the check that fails on a breaking change. If each held its own copy they would drift. If the models lived in the API's Lambda package, a published language would sit inside a deployable, where nothing says that others depend on it.

## Decision

`contracts` holds every published language: what a party outside the context reads and can break on. That is two things:

- **Cross-context events**, as before: one module per event, registered in `EVENT_SCHEMAS`, exported as JSON Schema to `schemas/`.
- **Public HTTP APIs**: one module per context, `contracts.<context>.api`, with the bodies the API accepts and returns.

The routes stay with the API deployable. Its `gen` task writes one OpenAPI document from the routes and the models to `contracts/openapi/api.json`, and everything else is made from that file: the gateway's routes, the web client and the compatibility check. Nobody edits it by hand; `gen-check` fails if it differs from the code.

Requests forbid unknown keys and are named `*Request`. Responses and events ignore them.

## Rules

- `contracts-cross-context-only`
- `contracts-extra-ignore`
- `json-native-cents`
- `api-expand-contract`

## Considered Options

- **API models in the API's package:** what the rule said before. One package fewer to touch per change, but the published shape is then an implementation detail of a Lambda, and the frontend would generate its client from inside a backend deployable.
- **A second shared package for API models:** separates the two kinds, but `backend/shared` would gain a package that follows the same rules as `contracts`.
- **A hand-written OpenAPI document as the source:** design-first, but the resolver would need models generated from it, and the two would have to be kept equal by a gate of their own.

## Consequences

- An API change is a change to `contracts`, so its checks run and the generated files are reviewed with it.
- Only one context has a public API, so there is one document. A second one adds `contracts.<context>.api` and its own file in `openapi/`.
- API Gateway's import doesn't read OpenAPI 3.1, so the gateway takes its routes from the document and leaves validating bodies to the resolver.
- `contracts` may be imported by adapters and entrypoints only, so no use case can take an API model as its input.
