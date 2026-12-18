# Schema formats and code generators for cross-context contracts and the API client

Research for issue #40, checked 2026-12-18. Feeds the grilling ticket *Cross-context contracts: schema source of truth and code generation* (#41).

Constraints carried in: Python 3.14 + Pydantic v2 + Ruff + ty (`all = error`); TypeScript 7 `tsc` + Oxlint + Oxfmt + Zod 4 (jitless) + bun + TanStack Query; tools pinned via mise/uv/bun; `contracts` lives at `backend/shared/contracts` and only `adapters`/`entrypoints` (and evals) import it; generated TS lives in `frontend/api-client` and only the frontend `api` layer imports it; API responses are parsed, never cast.

## Recommendation in one paragraph

Use **Pydantic v2 models as the single definition language** for both the published events and the HTTP API. `contracts` holds hand-written, frozen `ClaimSettled` Pydantic models; a mise task exports them to committed JSON Schema files (draft 2020-12), which is the language-neutral artefact other tools and reviewers read. The HTTP API's OpenAPI 3.1 document is **exported from the Powertools Event Handler routes** (`get_openapi_json_schema()`), which are typed with the same Pydantic models. **Orval 8** turns that OpenAPI into TanStack Query hooks + a fetch client + **Zod 4 schemas, with `override.fetch.runtimeValidation`** so every 2xx JSON response is `.parse()`d. All generated files are committed; CI reruns the generators and fails on `git status --porcelain` output. Round-trips use **hypothesis-jsonschema** `from_schema()` on the exported schema (with a `uuid` custom format). Nothing generates Python code, so Ruff/ty never see generated Python; generated TS passes `tsc` 7 strict and Oxlint as-is and only needs `oxfmt` run after generation.

## 1. Event schema source of truth (`ClaimSettled`)

| Candidate | Python (Pydantic v2) | TypeScript (types + Zod 4) | Maintenance / licence | Verdict |
|---|---|---|---|---|
| **Pydantic-first, export JSON Schema** | Is the source; no codegen | Via OpenAPI→Orval if the frontend ever needs it; otherwise not needed (all event consumers are Python) | pydantic 2.14.4, MIT, 2026-11-19 | **Chosen** |
| JSON Schema first + datamodel-code-generator | Generates clean Pydantic v2 for 3.14 (tested) | No maintained JSON-Schema→Zod codegen (see below) | datamodel-code-generator 0.114.0, MIT, released 2026-12-18 (near-daily releases) | Runner-up |
| TypeSpec | No Pydantic emitter. `@typespec/http-client-python` 0.40.2 emits full "Python SDKs" and peers on `@azure-tools/*` packages | No official Zod emitter (`typespec-zod` is `0.0.0-68`) | compiler 1.19.0, MIT, active | Lost: a third language, and Python still needs datamodel-codegen from its JSON Schema output |
| AsyncAPI | Modelina has a Pydantic preset | Modelina TS models, no Zod | @asyncapi/modelina 5.10.1 stable from 2025-10-19; v6 only as `-next` pre-releases (last 2026-09-01); Apache-2.0 | Lost: stale stable line, a document format with nothing consuming it |
| EventBridge Schema Registry | Code bindings for Go, Java, Python, TypeScript, downloaded as zips from console/API/IDE toolkits, not Pydantic | Plain TS, no Zod | Registry free; discovery 5 M events/month free tier. Supports "OpenAPI 3 and JSONSchema Draft4" | Lost: a runtime catalogue, not a build-time source; Draft 4 only; manual zip download |

Key facts:
- Pydantic v2 JSON Schema targets **Draft 2020-12 and OpenAPI 3.1.0**. `mode='validation'` (default) describes input; `mode='serialization'` describes dumped output (e.g. `Decimal` becomes `type: string`). No `$schema` key by default; add it with a `GenerateJsonSchema` subclass passed as `schema_generator`. https://pydantic.dev/docs/validation/latest/concepts/json_schema/
- **Empirical (pydantic 2.14.4, Python 3.14): the export is lossy for `Decimal` constraints.** `Annotated[Decimal, Field(ge=0, decimal_places=2)]` exported as `anyOf: [{type: number, minimum: 0}, {type: string}]` (validation) or bare `{type: string}` (serialization). `decimal_places` is never in the schema. Consequence: put money on the wire as integer minor units (`amount_minor: Annotated[int, Field(ge=0)]`) or a pattern-constrained string, so the schema says everything the model enforces. The round-trip test (section 5) caught this immediately.
- `extra="forbid"` exports as `additionalProperties: false`; `StrEnum` as `enum`; `UUID` as `format: uuid`; `date`/`datetime` as `format: date`/`date-time`; `Literal[1]` as `const: 1` (a usable `schema_version` field).
- datamodel-code-generator round-trip (tested): `--output-model-type pydantic_v2.BaseModel --target-python-version 3.14 --use-annotated --use-union-operator --formatters ruff-format ruff-check --disable-timestamp` produced correct models (`AwareDatetime`, `StrEnum`, `Literal[1]`). It does **not** carry `frozen=True` back, and member names follow the values (`north`, not `NORTH`). https://pypi.org/project/datamodel-code-generator/
- JSON Schema → Zod: `json-schema-to-zod` (2.8.1) is **archived** on GitHub. Zod 4's `z.fromJSONSchema()` is runtime-only and "experimental and is not considered part of Zod's stable API". https://zod.dev/json-schema
- EventBridge formats and bindings: https://docs.aws.amazon.com/eventbridge/latest/userguide/eb-schema.html, https://docs.aws.amazon.com/eventbridge/latest/userguide/eb-schema-code-bindings.html, pricing https://aws.amazon.com/eventbridge/pricing/
- TypeSpec Python emitter: https://github.com/microsoft/typespec/tree/main/packages/http-client-python (npm `@typespec/http-client-python` description: "TypeSpec emitter for Python SDKs").
- Modelina releases: https://github.com/asyncapi/modelina/releases

Why Pydantic-first wins here: every producer and consumer of `ClaimSettled` is Python (Claims publishing adapter, Analytics anti-corruption adapter, evals). The frontend reads claims through the HTTP API, not EventBridge. A JSON-Schema-first or TypeSpec source buys language neutrality nobody consumes and adds a generator whose output must then satisfy Ruff + ty. The committed JSON Schema file still gives a neutral, reviewable contract and a drift signal.

## 2. OpenAPI → frontend types + Zod 4

| Generator | Version (date) | Zod 4 | TanStack Query | Runtime response parsing | Status |
|---|---|---|---|---|---|
| **Orval** | 8.54.0 (2026-12-17), MIT, 8.0.0 since 2026-01-14 | Yes, baseline; pin `override.zod.version: 4`; `variant: 'mini'` available | `client: 'react-query'` with `httpClient: 'fetch'` | `override.fetch.runtimeValidation` (needs `schemas.type: 'zod'`): "2xx JSON responses are validated against the success schema"; optional `errorResponses` | **Chosen**; very active |
| Kubb | 5.42.0 core (2026-12-18), MIT, v5 stable since 2026-08-17 | `@kubb/plugin-zod` 5.14.2, Zod v4 | `@kubb/plugin-react-query` | Via a `validator` on the client plugin | Runner-up; active, plugin-heavy config |
| Hey API `@hey-api/openapi-ts` | 0.99.0 (2026-06-22), MIT, pre-1.0 | Zod plugin | TanStack Query plugin | Via validator plugin | Lost: no stable release since June, `main` unchanged since 2026-09-30, open "Is hey-api still maintained?" issue (2026-12-14) with 0.99 regressions, PRs limited to collaborators |
| openapi-zod-client | 1.18.3 (2025-02-10), ISC | Zodios-based | No | Zodios | Lost: no release in ~2 years, no TanStack Query |
| openapi-typescript | 7.13.0 (2026-02-11), MIT | No Zod | via openapi-react-query | No | Lost: types only, violates "parsed, never cast" |

Sources: Orval Zod guide https://orval.dev/docs/guides/zod, client-with-zod https://orval.dev/docs/guides/client-with-zod, output config reference (`schemas`, `override.fetch.runtimeValidation`) https://orval.dev/docs/reference/configuration/output; Kubb https://kubb.dev/plugins/plugin-react-query; Hey API status https://github.com/hey-api/hey-api/releases and the maintenance issue on https://github.com/hey-api/hey-api/issues; registry metadata from npmjs.org.

**Empirical check (bun 1.4.4, Orval 8.54.0, Zod 4.6.7, TanStack Query 5.108.8, TypeScript 7.1.2, Oxlint 1.98.0, Oxfmt 0.83.0):**

```ts
// orval.config.ts
export default defineConfig({
  claims: {
    input: { target: "../openapi.json" },
    output: {
      target: "./src/generated/claims.ts",
      client: "react-query",
      httpClient: "fetch",
      schemas: { path: "./src/generated/claims.zod.ts", type: "zod", mode: "single" },
      override: { zod: { version: 4 }, fetch: { runtimeValidation: true } },
    },
  },
});
```

- `bun run --bun orval` generated from a Powertools-exported OpenAPI 3.1 doc without errors.
- Generated fetchers call `ClaimSummary.parse(parsedBody)` on 2xx JSON. Zod output: `zod.uuid()`, `zod.iso.date()`, `zod.iso.datetime({ offset: true })`, `zod.int().min(0)`, `zod.enum([...])`, `zod.literal(1).default(1)`.
- `tsc` 7.1.2 passed with the project's strict flags (`strict`, `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`, `verbatimModuleSyntax`, `erasableSyntaxOnly`). Oxlint (`correctness`/`suspicious`/`perf` + `no-explicit-any`, `no-non-null-assertion`, `import/no-default-export`) passed with zero findings; no `any` in output. Type-aware Oxlint rules were not run.
- `oxfmt --check` **fails** on raw Orval output (quote style etc.), so the generate task must run `oxfmt` on the output (or Orval's `hooks.afterAllFilesWrite`) before the drift check.
- Gap: `additionalProperties: false` became `zod.object` (strips unknown keys), not `zod.strictObject`. Fine for a client.

### Where the OpenAPI document comes from

| Source | Implication |
|---|---|
| **Exported from Powertools route models** (chosen) | Routes and Pydantic request/response models are the truth; `get_openapi_json_schema()` writes it. Pydantic v2 ⇒ OpenAPI **3.1.0** by default. Requires `enable_validation=True`. Multiple Lambdas: `OpenAPIMerge.discover(...)`, with the caveat "Handler modules must be side-effect-free at import time" (so `compose()` must not run at import). https://docs.aws.amazon.com/powertools/python/latest/core/event_handler/openapi/ |
| Hand-written OpenAPI | Python needs datamodel-codegen to match it, or tests to prove route models agree; double maintenance |
| TypeSpec → OpenAPI | Same as hand-written plus a third language |

Tested: an `APIGatewayHttpResolver(enable_validation=True)` app with Powertools 3.42.1 exported 3.1.0 with components `ClaimSettledV1`, `Money`, `Region`, plus Powertools' own `HTTPValidationError`/`ValidationError`/`ResponseValidationError`. The typed error union in the TS `api` layer should map those too.

## 3. One source for both?

Yes, without contortions, if the one source is **Pydantic** rather than a schema language: events export JSON Schema, routes export OpenAPI 3.1 (whose schema objects are the same JSON Schema 2020-12 dialect), and only the API needs TS generation. If the frontend ever needs an event shape, expose it through an API response model and it arrives via Orval. A schema-language source (TypeSpec, AsyncAPI) would unify the documents but needs a second generator to get back to Pydantic, plus a Zod path that does not exist in maintained form.

## 4. Drift checks and lint treatment

- **mise task per artefact**, e.g. `//backend/shared/contracts:gen` (export JSON Schema) and `//frontend/api-client:gen` (export OpenAPI via `uv run`, then `bun run orval`, then `oxfmt`). Generators pinned: Orval/oxfmt exact in `package.json` + `bun.lock`; Python exporters use the workspace's locked Pydantic/Powertools.
- **CI check:** run the gen tasks, then fail if `git status --porcelain -- <generated paths>` prints anything. `git diff --exit-code` alone misses newly created untracked files.
- Determinism: sort keys and fix indentation when writing JSON (`json.dumps(..., indent=2, sort_keys=True)`); keep Orval's header free of timestamps (it has none by default); for datamodel-codegen, if ever used, `--disable-timestamp`.
- **Python lint:** no generated Python under the chosen option. Hand-written Pydantic models hit Ruff `TC003` (stdlib imports "into a type-checking block"), which would break Pydantic at runtime; set `lint.flake8-type-checking.runtime-evaluated-base-classes = ["pydantic.BaseModel"]`. Tested: datamodel-codegen output passed **ty 1.5.0 `--error all`** clean and Ruff `ALL` only flagged `ERA001` (generated header) and `TC003`, so even the runner-up would need no blanket exclude.
- **TS lint:** generated output is lint- and type-clean; keep it in `tsc` and Oxlint (it catches generator regressions), format with oxfmt in the gen task. If a future Orval release emits a finding, prefer a narrow Oxlint override on `frontend/api-client/src/generated/**` with a reason.

## 5. Round-trip testing with Hypothesis

- **hypothesis-jsonschema 0.23.3** (2026-12-15, MPL-2.0, Python ≥3.11, 3.14 classifier, requires `hypothesis>=6.172.0`). Maintained by Zac Hatfield-Dodds; two releases in Oct and Dec 2026 tracking Hypothesis's new `hypothesis.lowlevel.many()` API. Public API is one function, `from_schema`. README: "JSONSchema drafts 04, 05, and 07 are fully tested and working"; resolves non-recursive `$ref`s; "may make backwards-incompatible changes at any time before version 1.x". https://github.com/python-jsonschema/hypothesis-jsonschema
- **Tested on Pydantic's 2020-12 output** (`$defs` + `$ref`, `const`, `anyOf` with null): works for a flat event like `ClaimSettled`. `format: uuid` is **not** generated by default (it produced `""`), so pass `custom_formats={"uuid": st.uuids().map(str)}`.
- The rule: `doc → Model.model_validate(doc) → model_dump_json() → model_validate_json() == model`, 300 examples, green for both validation- and serialization-mode schemas once money was integer minor units. With `Decimal(decimal_places=2)` it failed straight away, showing that the schema and the model disagreed. That is the test doing its job.
- Alternative without the extra dependency: `st.builds(Model)` from type hints ignores `Field` constraints; Pydantic v2 has no Hypothesis plugin. For the API, Schemathesis 4.36.3 (MIT, 2026-12-17) can property-test the exported OpenAPI against a running handler; optional.

## Versions checked (2026-12-18)

PyPI: pydantic 2.14.4, aws-lambda-powertools 3.42.1, datamodel-code-generator 0.114.0, hypothesis 6.177.1, hypothesis-jsonschema 0.23.3, schemathesis 4.36.3, ruff 0.17.8, ty 1.5.0. npm: orval 8.54.0, @kubb/core 5.42.0, @kubb/plugin-zod 5.14.2, @hey-api/openapi-ts 0.99.0, openapi-zod-client 1.18.3, openapi-typescript 7.13.0, zod 4.6.7, @typespec/compiler 1.19.0, @asyncapi/modelina 5.10.1, json-schema-to-zod 2.8.1 (archived), typescript 7.1.2, oxlint 1.98.0, oxfmt 0.83.0, @tanstack/react-query 5.108.8.

## Left for the grilling ticket

Schema versioning and evolution (the `schema_version: Literal[1]` const shown here is one option), file layout inside `contracts`, whether to also upload the JSON Schema to the EventBridge registry for discovery, and money representation on the wire.
