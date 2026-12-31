# Backend coding standards

The rules every change under `backend/` is held to. Rule format, IDs and the rules that span every area: [root `CODING_STANDARDS.md`](../CODING_STANDARDS.md).

## Structure

- **`package-depth`** · Every backend package sits at exactly `backend/<group>/<package>`; a group is a context, `shared` or `tooling`.
  - *Why:* uv members, mise `config_roots` and test paths each use one glob, so adding a package never edits a glob (`docs/adr/0001-repo-structure-by-language-with-context-deployables.md`).
  - *Enforced:* uv workspace + mise `config_roots` glob (no fixture: see `gates-without-fixtures`)
- **`shared-holds-platform-and-contracts`** · `backend/shared/` holds only `platform` (import name `capstone_platform`) and `contracts`.
  - *Why:* no shared kernel; `platform` would shadow the standard library module (`docs/adr/0001-repo-structure-by-language-with-context-deployables.md`).
  - *Enforced:* review
- **`core-layers`** · A context `core` has exactly the layers `domain`, `application`, `adapters`; entrypoints live in deployable packages.
  - *Why:* see `docs/adr/0001-repo-structure-by-language-with-context-deployables.md`.
  - *Enforced:* import-linter `exhaustive` layers · fixture `planted/import-linter-domain-imports-application`
- **`deployable-per-dependency-set`** · One deployable package per distinct dependency set, not one per Lambda.
  - *Why:* each zip holds only its own dependency closure (`docs/adr/0001-repo-structure-by-language-with-context-deployables.md`).
  - *Enforced:* review

### Import boundaries (Python)

Each rule below is an import-linter contract in the root `pyproject.toml`, named as quoted; `mise run lint-imports` runs them all, from `check` and prek.

- **`layers-point-inward`** · "Context core layers point inward": in a context `core`, `adapters` → `application` → `domain` only, and no other top-level folders (`exhaustive`).
  - *Why:* the domain stays a functional core that knows nothing of I/O or delivery.
  - *Enforced:* import-linter · fixture `planted/import-linter-domain-imports-application`
- **`contexts-independent`** · "Contexts are independent": `claims_handling` and `portfolio_analytics` never import each other.
  - *Why:* no shared kernel; contexts talk only through `contracts`.
  - *Enforced:* import-linter · fixture `planted/import-linter-context-imports-context`
- **`private-modules`** · "Private modules are imported only from their own package": `_internal/` and `_`-prefixed modules are imported only from inside their parent package; a module's interface is its `__init__.py` (with `__all__`) and its non-underscore root files.
  - *Why:* deep modules: callers depend on the interface, so the implementation can change freely.
  - *Enforced:* import-linter · fixture `planted/import-linter-deep-import-into-internal`
- **`tests-in-import-scope`** · Tests are in scope: each package's tests are a uniquely named root package (`<import_name>_tests`), so the rules above apply to them; a test of an internal seam is colocated in the module (`_internal/test_*.py`), never an exemption.
  - *Why:* tests that reach internals break on every refactor.
  - *Enforced:* import-linter · fixture `planted/import-linter-test-imports-private-module`
- **`siblings-acyclic`** · "Sibling modules form no cycles": sibling modules within any package never import each other in a cycle.
  - *Why:* a cycle means two modules are really one; split or merge them.
  - *Enforced:* import-linter (no fixture: see `gates-without-fixtures`)
- **`domain-free-of-io`** · "Domain stays free of I/O and framework libraries": `domain` never imports `boto3`, `botocore`, `pydantic`, `strands` or `aws_lambda_powertools`; "Application layer does not use pydantic".
  - *Why:* the domain is pure and synchronous; validation libraries belong at the edges.
  - *Enforced:* import-linter · fixture `planted/import-linter-domain-imports-boto3` · fixture `planted/import-linter-application-imports-pydantic`
- **`shared-at-the-edges`** · "Only adapters and entrypoints import contracts and capstone_platform"; "Shared packages never import a context or tooling"; "capstone_platform never imports contracts".
  - *Why:* published language and technical helpers stay at the edges and never grow domain knowledge.
  - *Enforced:* import-linter · fixture `planted/import-linter-application-imports-contracts` · fixture `planted/import-linter-platform-imports-context`
- **`deployables-above-core`** · "Deployable entrypoints sit above their core"; "Deployables call application, never domain": deployables sit in a layer above their context's `core` as independent siblings and never import `<ctx>.domain` directly (a tooling deployable such as `cost_guard` carries its own core, with `entrypoints` on top); each new deployable adds itself to `root_packages` and those contracts (recipe in the root `pyproject.toml`).
  - *Why:* entrypoints call use cases, so domain changes don't ripple into handlers (`docs/adr/0001-repo-structure-by-language-with-context-deployables.md`).
  - *Enforced:* import-linter · fixture `planted/import-linter-deployable-imports-domain`
- **`tooling-isolated`** · Tooling (`evals`, `claimgen`, `cost_guard`, `staff_users`, `macie_checks`, `persona_tokens`) never imports a context or deployable, and contexts and deployables never import tooling; "Tooling packages are independent"; `claimgen` never imports `contracts`.
  - *Why:* evals never share code with what they measure: they call the deployed system, or start a deployable's own command as a separate process; and claimgen's Source Record stays its own model.
  - *Enforced:* import-linter · fixture `planted/import-linter-tooling-imports-context`
- **`claimgen-fields`** · claimgen's list of field paths (`FIELD_PATHS`) and the generated blueprint name the same fields; add or rename a field in both, then run claimgen's `generate`.
  - *Why:* claimgen keeps its own list so that Claims Handling isn't scored with its own answers; a field in only one list is extracted and never scored, or the reverse.
  - *Enforced:* `//:check-claimgen-fields` in `check`, from claimgen's and infra's · fixture `planted/claimgen-field-drift`
- **`personas-swept`** · Every Persona's username (`persona-<id>`) is written out in the sweeper's `TEST_USERNAMES`; add a Persona to `personas.json` and to that list.
  - *Why:* the list stays hand-written so that a mistake elsewhere can't delete a real Adjuster's Claims; a Persona missing from it leaves Claims in `dev` that nobody notices.
  - *Enforced:* `//:check-swept-personas` in `check`, from staff-users', Claims Handling core's and the web app's, and prek · fixture `planted/persona-not-swept`
- **`payout-rules-cited`** · Every payout rule the settlement calculation applies is a `PayoutRule`: its clause, and words of that clause that contain the figure the code uses.
  - *Why:* a mistyped figure, or a new edition of the Policy, would pay a wrong amount and still cite a clause.
  - *Enforced:* `test_payout_rules.py` in `test` · fixture `planted/payout-rule-stale-figure`
- **`policy-questions-cited`** · Every Policy question in the Golden Set names clauses that exist in the Policy and that a search can find.
  - *Why:* a mistyped clause id would count as a miss of the search in every Eval Run.
  - *Enforced:* `test_policy_questions.py` in `test`, and `policy-questions` in evals' `check` · fixture `planted/policy-question-unknown-clause`
- **`import-linter-no-baseline`** · No baseline: `ignore_imports` starts empty, each entry carries an inline comment saying why, and `unmatched_ignore_imports_alerting = "error"` fails stale entries.
  - *Why:* exceptions stay visible and die with the code that needed them.
  - *Enforced:* import-linter (no fixture: see `gates-without-fixtures`)

## Python

- **`ruff-clean`** · Code passes `ruff check` and `ruff format --check` with the root `ruff.toml`, the only Ruff config.
  - *Why:* one style and one rule set across packages.
  - *Enforced:* Ruff in `check` and prek · fixture `planted/ruff-unused-import`
- **`ruff-select-exact`** · Ruff selects exactly the agreed stable codes `E W F I N UP B A C4 C90 DTZ T20 PT RET SIM TID TC ARG PTH ERA PL RUF ASYNC S BLE TRY EM G FBT PERF D ANN PGH`, never `ALL`, never `preview`.
  - *Why:* explicit stable codes mean a Ruff upgrade never changes the rules silently.
  - *Enforced:* config guard · fixture `planted/ruff-select-weakened` · fixture `planted/ruff-select-all` · fixture `planted/ruff-preview-on`
- **`ruff-only-test-ignore`** · The only per-file ignore is `S101` in `backend/*/*/tests/**`; no `ignore`/`extend-ignore`; no nested `ruff.toml` or `[tool.ruff]`.
  - *Why:* every other exception is an inline, expiring suppression that review can see.
  - *Enforced:* config guard · fixture `planted/ruff-extra-per-file-ignore`
- **`docstrings-on-public`** · Line length 88; Google-style docstrings on public modules, classes and functions (tests included); `_internal/` and `_`-prefixed modules are exempt.
  - *Why:* docstrings say *what* and *why* at the interface; types already say the rest.
  - *Enforced:* Ruff `D`, config guard · fixture `planted/ruff-select-weakened`
- **`complexity-defaults`** · Complexity limits stay at Ruff's defaults and fail the build: `C901` (10), `PLR0911` (6 returns), `PLR0912` (12 branches), `PLR0915` (50 statements). No module-length cap.
  - *Why:* small functions without pushing shallow module splits (#38).
  - *Enforced:* Ruff, config guard · fixture `planted/ruff-too-many-returns`
- **`banned-imports`** · Never import `anyio`, Powertools `Tracer`/`aws_lambda_powertools.tracing` or `aws_xray_sdk`.
  - *Why:* stdlib asyncio is the house async API; tracing is OpenTelemetry.
  - *Enforced:* Ruff `TID251` · fixture `planted/ruff-banned-anyio`
- **`py-no-mock`** · No `unittest.mock`; use an in-memory fake. An unavoidable third-party edge may suppress `TID251` inline with its reason.
  - *Why:* mocks drift from real behaviour; fakes are shared and kept honest (#33).
  - *Enforced:* Ruff `TID251` + suppression guard (no fixture of its own: see `gates-without-fixtures`)
- **`ty-all-errors`** · ty passes with every rule an error (`ty.toml`: `[rules] all = "error"`, no overrides, no nested ty config).
  - *Why:* type errors block the build, not just the editor.
  - *Enforced:* ty in `typecheck`, prek, config guard · fixture `planted/ty-type-error` · fixture `planted/ty-weakened`
- **`py-suppression-format`** · Every inline suppression names its rule, a reason and an expiry date: `# noqa: S603 -- <why> (expires YYYY-MM-DD)`, same for `# ty: ignore[<rule>]`. It is valid through that date. Blanket `# noqa`/`# type: ignore` are banned.
  - *Why:* exceptions can't become permanent; renewing one is a visible decision.
  - *Enforced:* suppression guard, Ruff `PGH`, `RUF100` · fixture `planted/suppression-reasonless` · fixture `planted/suppression-expired`
- **`error-category-names`** · Error category classes keep ADR 0003's names (`InvalidInput`, `NotFound`, `Conflict`, `Forbidden`, `Unavailable`, `UpstreamFailed`) without an `Error` suffix; every leaf and context base ends in `Error`. The six names are Ruff `N818`'s `extend-ignore-names`, nothing else is.
  - *Why:* callers and Step Functions match on the category names, which read as outcomes (`docs/adr/0003-per-context-error-categories-and-category-named-step-functions-errors.md`).
  - *Enforced:* Ruff `N818`, config guard · fixture `planted/ruff-select-weakened`

## Database (Claims Handling)

- **`migrations-signed`** · Atlas writes every migration from a `schema.sql` change (`mise run //backend/claims-handling/core:migration <name>`) and signs it in `atlas.sum`; nobody edits one by hand. The exception is what free Atlas can't manage (extensions, roles, a schema besides `public`): write that by hand in a migration of its own, sign it, and check it with an `integration` test.
  - *Why:* an edited migration no longer matches what other databases already ran (`docs/contexts/claims-handling/adr/0001-hand-written-sql-over-the-data-api.md`).
  - *Enforced:* `migrations:validate` in `lint` and prek, and the migrator at deploy time · fixture `planted/migration-tampered`
- **`schema-matches-migrations`** · `schema.sql` holds the whole schema, and the migrations add up to exactly it.
  - *Why:* a schema change without a migration works nowhere but on paper.
  - *Enforced:* `migrations:drift` before `test:integration` · fixture `planted/migration-missing`
- **`migrations-expand-only`** · The newest migration only expands the schema: it destroys nothing, adds no `NOT NULL` column without a default, and makes no other change that existing rows or the old code can break.
  - *Why:* the old code still runs while a migration lands, on tables that hold rows (`docs/contexts/claims-handling/adr/0001-hand-written-sql-over-the-data-api.md`).
  - *Enforced:* `migrations:expand-only` before `test:integration`, for what Atlas's destructive and data-dependent checks find · fixture `planted/migration-destructive` · fixture `planted/migration-not-null-without-default`; the rest, such as a new `CHECK` or a changed column type: review
- **`named-queries-prepare`** · SQL lives in named queries (`queries/*.sql`, `-- name: <query>`), and each one prepares against the migrated schema.
  - *Why:* to every other gate a query is only a string.
  - *Enforced:* `queries:prepare`, part of `test:integration` · fixture `planted/named-query-missing-column`
- **`sql-style`** · `schema.sql` and the named queries pass sqlfluff (Postgres dialect); generated migrations are exempt.
  - *Why:* one style for the SQL people write.
  - *Enforced:* `lint:sql` in `lint` and prek · fixture `planted/sqlfluff-lowercase-keyword`

## Testing (Python)

- **`test-tiers`** · Unmarked tests are `unit` (1 s, loopback only); any other test carries exactly one of `integration`, `cloud`, `eval`. The root `mise run test` runs every project's default `test` (`unit` for Python, plus bun and `//infra:test`); `mise run test:integration` runs the `integration` tier (its own required CI job); `mise run test:cloud` runs the `cloud` tier.
  - *Why:* tasks select tiers by marker, so a test's tier must be unambiguous.
  - *Enforced:* root `conftest.py`, `--strict-markers` · fixture `planted/pytest-two-tier-markers` · fixture `planted/pytest-unknown-marker` · fixture `planted/pytest-unit-socket`
- **`test-timeouts`** · Per-test timeouts: `unit` 1 s, or 30 s when it uses the moto server fixture (importing moto and building botocore clients takes seconds under a parallel `check`); `integration` 60 s, `cloud` 300 s, `eval` 900 s. A test that needs more sets `pytest.mark.timeout(n)` with a comment saying why; an explicit timeout wins over its tier's.
  - *Why:* a hung test fails fast, and every slow one is visible.
  - *Enforced:* root `conftest.py`, `pytest-timeout`
- **`no-real-aws-in-tests`** · Outside `cloud`, tests see only dummy AWS credentials and a local endpoint; adapter tests use the `moto` fixture, never `mock_aws` patching.
  - *Why:* a unit test must never reach real AWS.
  - *Enforced:* root `conftest.py` credential guard · fixture `planted/aws-credential-guard`
- **`core-coverage`** · `domain` + `application` keep ≥ 95 % branch coverage per package at `unit`.
  - *Why:* the functional core is where behaviour lives.
  - *Enforced:* `mise run :coverage` · fixture `planted/coverage-untested-domain-branch`

## Contracts

- **`event-schema-registry`** · Every event model is listed in `contracts.EVENT_SCHEMAS`, and its validation-mode JSON Schema equals its serialization-mode one.
  - *Why:* the registry is what `gen` exports, and types like `Decimal` export differently per mode, so the schema would lie.
  - *Enforced:* contracts test `test_validation_schema_equals_serialization_schema` · fixture `planted/contracts-decimal-constraint`
- **`event-changes-additive`** · Within a version, event schema changes are additive only (new optional fields).
  - *Why:* context stacks deploy independently, so a removed or narrowed field breaks a consumer silently.
  - *Enforced:* `//:compat-check` (oasdiff `--fail-on WARN` vs the merge-base), CI only
- **`published-list-additions`** · A value added to a list that an API response already sends (a state, a warning) is named in `oasdiff-ignore.txt`, one line per route and property, and the page handles it before anything sends it.
  - *Why:* a page that was opened before the deploy refuses an answer with a value it doesn't know.
  - *Enforced:* `//:compat-check`, CI only · fixture `planted/compat-unlisted-enum-value`

## Review-only rules

Rules no tool can check. `/code-review` holds every change to them.

### Structure and modules

- **`no-async-domain`** · No `async def` in `domain`.
  - *Why:* the domain is a pure functional core, and async there means I/O has leaked in.
  - *Enforced:* review
- **`platform-no-domain-terms`** · `capstone_platform` holds no domain terms (Claim, Policy, Adjuster, Region and so on).
  - *Why:* a domain term in `platform` is the start of a shared kernel.
  - *Enforced:* review
- **`split-by-concept`** · Split by concept, not by size: a module holds one concept behind one interface, and a file over ~400 lines must justify itself.
  - *Why:* a hard length cap pushes shallow splits, and the complexity rules already bound functions.
  - *Enforced:* review
- **`explicit-all`** · Every package's `__init__.py` lists its interface in an explicit `__all__`.
  - *Why:* import-linter blocks private imports, but only `__all__` says which public names are the interface.
  - *Enforced:* review
- **`docstrings-say-why`** · Docstrings on public interfaces say *what* and *why*, never the types; ports document their contract, including the errors they raise.
  - *Why:* the types are already in the signature, and callers need the contract.
  - *Enforced:* review

### Python: async

- **`to-thread-at-edges`** · `asyncio.to_thread` appears only in `adapters/` and `capstone_platform`.
  - *Why:* blocking I/O is wrapped once, at the edge.
  - *Enforced:* review
- **`bounded-fan-out`** · Every fan-out uses `asyncio.TaskGroup` (never bare `gather`) and is bounded by an `asyncio.Semaphore` inside the adapter.
  - *Why:* unbounded fan-out exhausts the thread pool and the connection pool.
  - *Enforced:* review
- **`botocore-deadlines`** · botocore `connect_timeout`, `read_timeout` and `retries` are the real deadlines; `asyncio.timeout` is only a backstop.
  - *Why:* cancelling a task doesn't stop its thread.
  - *Enforced:* review
- **`one-boto3-session`** · No `boto3.resource` and no `boto3.client()` on the default session: one `Session` per process, with clients built once in `compose`.
  - *Why:* the default session isn't safe to share across threads, and per-call clients cost time.
  - *Enforced:* review
- **`loop-bound-primitives`** · Semaphores, locks and other loop-bound primitives are created per invocation or lazily on the runner's loop, never at module scope.
  - *Why:* a primitive bound to a dead loop fails on the next invocation.
  - *Enforced:* review
- **`pool-sizes-derived`** · Adapter semaphore ≤ executor workers ≤ botocore `max_pool_connections`, all derived from one setting.
  - *Why:* any mismatch turns into queueing or pool-full warnings under load.
  - *Enforced:* review
- **`sync-handlers-with-runner`** · Lambda handlers are sync and drive async code through a module-level `asyncio.Runner` from `capstone_platform`.
  - *Why:* the loop and its clients survive across warm invocations.
  - *Enforced:* review

### Python: models, errors and composition

- **`frozen-dataclasses`** · `domain` and `application` types are `@dataclass(frozen=True, slots=True, kw_only=True)`; exceptions are the one exception (see `errors-are-kw-only-dataclasses`).
  - *Why:* immutable, cheap and unambiguous at the call site.
  - *Enforced:* review
- **`command-in-result-out`** · Use cases take a command dataclass and return a result dataclass, never a bare flag or tuple; a command that would hold only one id or one domain object may be that value itself. Conversion happens only in entrypoints (model → command) and adapters (wire ↔ domain).
  - *Why:* the core never sees wire shapes, and a bare `True` doesn't say what is true.
  - *Enforced:* review
- **`pydantic-extra-policy`** · Inbound Pydantic models we own use `ConfigDict(frozen=True, extra="forbid")`; API responses, events and the AWS payloads we consume use `extra="ignore"`.
  - *Why:* reject junk in what we control, and tolerate AWS adding fields.
  - *Enforced:* review
- **`outcomes-are-values`** · Expected business outcomes (denied, needs review, Guardrail intervened, model abstained) are return values, never exceptions; no Result library.
  - *Why:* exceptions are for failures, and outcomes are part of the use case's contract (`docs/adr/0003-per-context-error-categories-and-category-named-step-functions-errors.md`).
  - *Enforced:* review
- **`error-category-hierarchy`** · Each context has its own `<Context>Error` category hierarchy; every leaf subclasses exactly one category, leaves never subclass leaves, and a bare category is never raised.
  - *Why:* callers react to six stable categories, not to leaf names (`docs/adr/0003-per-context-error-categories-and-category-named-step-functions-errors.md`).
  - *Enforced:* review
- **`classify-by-meaning`** · Classify by meaning to the caller: a dependency's correct "no" maps to its category (`NoSuchKey` → a `NotFound` leaf), and only a failing dependency becomes an `UpstreamError` leaf carrying `dependency` and `raise ... from exc`.
  - *Why:* a missing document is not an outage, and retries must target only real outages (`docs/adr/0003-per-context-error-categories-and-category-named-step-functions-errors.md`).
  - *Enforced:* review
- **`errors-live-with-interface`** · Domain errors live in their concept module, port errors live next to their `Protocol`, and raw botocore exceptions never reach `application`.
  - *Why:* errors are part of an interface, and botocore is an adapter detail (`docs/adr/0003-per-context-error-categories-and-category-named-step-functions-errors.md`).
  - *Enforced:* review
- **`translate-errors-once`** · No error wrapping module → module inside a context; `capstone_platform` raises only its own technical errors, which adapters translate; errors never cross contexts.
  - *Why:* each boundary translates once, and contexts talk only through events (`docs/adr/0003-per-context-error-categories-and-category-named-step-functions-errors.md`).
  - *Enforced:* review
- **`except-exception-in-entrypoints`** · `except Exception` appears only in entrypoints and around a parser of untrusted files, which logs the error's class name and answers as for a bad file. Entrypoints map categories to HTTP codes (422/404/409/403/503/502, else 500) with a stable `code` and never echo exception text in a 5xx.
  - *Why:* one mapping point, and internals never leak to clients; a stranger's bytes break a parser in ways it doesn't list (`docs/adr/0003-per-context-error-categories-and-category-named-step-functions-errors.md`).
  - *Enforced:* review
- **`step-functions-category-errors`** · Step Functions task Lambdas re-raise through `capstone_platform.step_functions.task_error` as category-named errors, with the leaf name in `Cause`; an error no category fits is a bug and becomes `UpstreamFailed`, which nothing retries.
  - *Why:* state machines `Retry`/`Catch` on stable names (`docs/adr/0003-per-context-error-categories-and-category-named-step-functions-errors.md`).
  - *Enforced:* review
- **`tools-return-expected-failures`** · Strands `@tool`s catch the context base error and return a structured result (`Forbidden` is never retried by rephrasing); unexpected exceptions propagate.
  - *Why:* the model can recover from expected failures but must not paper over bugs (`docs/adr/0003-per-context-error-categories-and-category-named-step-functions-errors.md`).
  - *Enforced:* review
- **`errors-are-kw-only-dataclasses`** · Errors, in every layer, are `@dataclass(kw_only=True)` exceptions (never frozen or slotted) with typed fields; a leaf's message is built from those fields and carries IDs only.
  - *Why:* messages end up in logs, which must hold no PII or document content; `contextlib` and `asyncio` assign `__traceback__`, which a frozen dataclass refuses (`docs/adr/0003-per-context-error-categories-and-category-named-step-functions-errors.md`).
  - *Enforced:* review
- **`one-compose`** · Each deployable has one hand-written `compose(settings) -> UseCases` in `entrypoints`, run once per cold start; no DI container.
  - *Why:* wiring stays explicit, greppable and testable.
  - *Enforced:* review
- **`use-case-shape`** · A use case is a frozen dataclass whose fields are its ports, with `async def __call__(cmd)`.
  - *Why:* tests build it directly from the fakes.
  - *Enforced:* review
- **`one-settings-class`** · Each deployable has one `pydantic-settings` `Settings` class, read only in the entrypoint and passed to `compose`. Functions of it that get a different environment, because they may reach less, have a class and a `compose_*` of their own.
  - *Why:* config is parsed and validated once, at the edge.
  - *Enforced:* review
- **`protocol-ports`** · Ports are `typing.Protocol`, never ABCs; use PEP 695 `type` aliases and generics; type boto3 clients with `types-boto3`.
  - *Why:* structural typing keeps fakes free of inheritance, and the modern syntax is the 3.14 default.
  - *Enforced:* review
- **`no-future-annotations`** · No `from __future__ import annotations`.
  - *Why:* PEP 649 deferred annotations are the default in 3.14.
  - *Enforced:* review

### Python: logging, tracing, IDs and time

- **`logging-layers`** · The domain never logs; `application` and `adapters` use stdlib `logging.getLogger(__name__)`; only an entrypoint calls `capstone_platform.configure_logging`, once, at module scope. Messages are constant templates and values go in `extra`; a context lists the extra fields it may log in its adapters' `LOG_FIELDS`.
  - *Why:* `application` needn't import `capstone_platform`, one place owns the log config, and its allowlist formatter drops every argument and unlisted field.
  - *Enforced:* review
- **`otel-api-only`** · Tracing uses `opentelemetry-api` only, with spans created in `capstone_platform` and adapters. An entrypoint calls `configure_tracing` once and names the ids it works on with `annotate`: ids only, before anything can fail.
  - *Why:* one trace model end to end, whose traces are found by id (`docs/adr/0002-opentelemetry-over-x-ray-sdk-and-powertools-tracer.md`).
  - *Enforced:* review
- **`ten-custom-metrics`** · A custom metric is a name in its context's `Metric` enum, written through `capstone_platform.Metrics` with `service` as its only dimension. AWS's own metrics come first, and a breakdown (by kind, by route) is a Logs Insights query. Ten in the whole account.
  - *Why:* the eleventh costs $0.30 a month, and each new dimension value is a metric of its own.
  - *Enforced:* `claims_handling_tests/test_metrics.py` for the number; the rest: review
- **`uuid7-ids`** · Entity IDs are UUIDv7 (`uuid.uuid7()`) from the `IdGenerator` port, typed as a `NewType` over `UUID` (e.g. `ClaimId`).
  - *Why:* time-ordered IDs index well, and `NewType` stops a `PolicyId` passing as a `ClaimId`.
  - *Enforced:* review
- **`clock-and-ids-are-ports`** · `Clock` and `IdGenerator` are `application` ports; the domain receives `now` and new IDs as plain arguments.
  - *Why:* the domain stays deterministic and trivially testable.
  - *Enforced:* review
- **`utc-iso-z`** · `Clock` returns UTC, and datetimes serialise as ISO 8601 with `Z`.
  - *Why:* one time zone on the wire removes a whole class of bugs.
  - *Enforced:* review
- **`value-objects-validate`** · Value objects validate in `__post_init__` and raise `InvalidInput` leaves.
  - *Why:* an invalid value object can't exist.
  - *Enforced:* review
- **`idempotent-redelivery`** · Where redelivery is possible, Powertools Idempotency wraps the sync handler, and every mutating adapter call is idempotent by design (provisional until the first redeliverable entrypoint).
  - *Why:* S3, EventBridge and Step Functions all deliver at least once.
  - *Enforced:* review

### Security

- **`telemetry-content-off`** · Every logger goes through the allowlist formatter of `capstone_platform.configure_logging`; GenAI content capture is off in OTel, Strands and AgentCore; Bedrock model-invocation logging is off.
  - *Why:* backstops for `log-allowlist`, because prompts and completions hold document content.
  - *Enforced:* review
- **`secrets-at-cold-start`** · Secrets are fetched at cold start through Powertools Parameters, never from environment variables; no `.env` files. One exception: `persona_tokens` reads a Persona's password from SSM on every request.
  - *Why:* environment variables show up in consoles, logs and crash dumps. `mise run //infra:users:personas` replaces the passwords while functions are warm, and one that kept the old password would fail until AWS retired it.
  - *Enforced:* review
- **`validate-every-boundary`** · Every boundary validates: API Gateway request validator and body-size limit, Pydantic `extra="forbid"`, presigned POST size and content-type conditions, magic bytes and page count before BDA, consumed events in the anti-corruption adapter.
  - *Why:* each boundary trusts nothing from the one before.
  - *Enforced:* review
- **`documents-are-data`** · Document-derived text goes to models as delimited data, never as instructions, and model output is parsed into a schema before anything acts on it.
  - *Why:* documents are attacker-controlled (indirect prompt injection) (`docs/adr/0004-guardrails-on-document-derived-text-with-a-switch.md`).
  - *Enforced:* review
- **`text-to-sql-user-scoped`** · Text-to-SQL output runs only under user-scoped Lake Formation credentials.
  - *Why:* generated SQL is untrusted, so the credentials, not the prompt, limit what it reads.
  - *Enforced:* review
- **`guardrail-every-model-call`** · Every model call carrying user input or document-derived text goes through a Guardrail whose ID and version are settings with no default; an unguarded call carries a comment saying why.
  - *Why:* see `docs/adr/0004-guardrails-on-document-derived-text-with-a-switch.md`.
  - *Enforced:* review
- **`guardrail-switch`** · Only the document-derived call site's `guardrail` switch can be `off`; "off" is an explicit value, and each bypassed call emits `guardrail_bypassed`.
  - *Why:* user input is always guarded, and a bypass is always visible (`docs/adr/0004-guardrails-on-document-derived-text-with-a-switch.md`).
  - *Enforced:* review

### Testing

- **`contract-suite-per-port`** · Each port has one abstract contract suite, covering its error categories, parametrised over the in-memory fake and the real adapter.
  - *Why:* it proves the fake behaves like the real thing.
  - *Enforced:* review
- **`builders-for-test-data`** · Test data comes from each context's `builders` module of plain functions with valid defaults and keyword overrides; no factory_boy or polyfactory.
  - *Why:* builders read as domain language and return real frozen dataclasses.
  - *Enforced:* review
- **`hypothesis-where-wide`** · Hypothesis covers value-object validation, domain invariants and wire round-trips; it is not the default for use-case tests.
  - *Why:* property tests pay off where the input space is wide.
  - *Enforced:* review
- **`test-file-per-behaviour`** · One test file per behaviour area; test classes only for contract suites.
  - *Why:* behaviour, not class structure, organises tests.
  - *Enforced:* review
- **`pragma-no-cover-why`** · Every `# pragma: no cover` carries an inline why.
  - *Why:* the coverage gate is honest only if its exclusions are justified.
  - *Enforced:* review
- **`no-session-async-fixtures`** · No session-scoped async fixtures; shared expensive resources (Floci, the moto server) are sync fixtures.
  - *Why:* test loops are function-scoped, so a session-scoped async fixture would cross loops.
  - *Enforced:* review
- **`cloud-tests-assert-structure`** · `cloud` tests assert structure and contract, never generated content, and use the cheapest model or configuration that exercises the path.
  - *Why:* quality belongs to evals, and `cloud` runs cost money.
  - *Enforced:* review

### Contracts and events

- **`contracts-cross-context-only`** · `contracts` holds published languages and nothing else: cross-context events, one registered module per event with the version in the class name (`ClaimSettledV1`), and each context's public HTTP API in `contracts.<context>.api`.
  - *Why:* a context's API is read by the gateway, the web client and the compatibility check, so its models are published like an event's; anything else here would be a shared kernel (`docs/adr/0007-contracts-holds-every-published-language.md`).
  - *Enforced:* contracts test `test_every_module_is_a_registered_event_or_a_public_api` · fixture `planted/contracts-unpublished-module`
- **`stable-detail-type`** · EventBridge `detail-type` stays stable, and `detail.schema_version` is a `Literal[N]` const.
  - *Why:* rules can match on the version once a v2 exists, without renaming the event.
  - *Enforced:* review
- **`breaking-event-new-version`** · A breaking event change adds a new version class and schema file, and the producer dual-publishes until every consumer has moved; the PR deleting the old version names them.
  - *Why:* context stacks deploy independently.
  - *Enforced:* review
- **`contracts-extra-ignore`** · Contract models use `extra="ignore"`, except API request models (named `*Request`), which use `extra="forbid"`.
  - *Why:* consumers are tolerant readers, so an older consumer must accept a newer producer's added field; a request is the other way round, and a client's typo has to fail.
  - *Enforced:* contracts test `test_only_requests_forbid_unknown_keys` · fixture `planted/contracts-request-ignores-unknown-keys`
- **`json-native-cents`** · Contract and API fields are JSON-native only (a `UUID`, `date` or `datetime` travels as its string), and a typed money field is integer cents named `*_cents`, never `Decimal` or `float`. An Extracted Field's normalised value is no typed field: it stays canonical text whatever its kind, an amount as `8400.00`.
  - *Why:* `Decimal` constraints vanish from the exported schema, and floats round; one list holds fields of every kind, so its values share one type.
  - *Enforced:* review
- **`api-expand-contract`** · API changes follow expand → migrate → contract: add, deploy, move the frontend, then remove in a later PR.
  - *Why:* the SPA is the only client, so there's no URL versioning.
  - *Enforced:* review

### Cost

- **`bedrock-max-tokens`** · Every Bedrock call sets `maxTokens`.
  - *Why:* an unbounded completion is an unbounded bill.
  - *Enforced:* review
- **`agent-iteration-cap`** · Every agent has a cap on iterations or tool calls.
  - *Why:* a looping agent burns tokens until something stops it.
  - *Enforced:* review
- **`eval-case-cap`** · Every eval run has a case cap.
  - *Why:* evals call real models, so a run's cost must be known up front.
  - *Enforced:* `evals run` refuses more than 40 documents or 40 Policy questions; tested in `test_cli.py` and `test_policy_search.py`
