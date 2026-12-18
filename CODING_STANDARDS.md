# Coding standards

The rules every change is held to. `/code-review` and implementing agents read this file.

**Rule format:** one line stating the rule, then one line of *why*, then a tag:

- `[tool: <gate>]`: `mise run check` fails when the rule is broken. Each tool-enforced rule has a planted-violation fixture under `backend/tooling/repo-checks/planted/`.
- `[review]`: tools can't check it; `/code-review` does.

Named fallback tools (what to switch to if a pick fails us) are listed per area, never configured.

## Structure

- Every backend package sits at exactly `backend/<group>/<package>`; a group is a context, `shared` or `tooling`.
  *Why:* uv members, mise `config_roots` and test paths each use one glob, so adding a package never edits a glob. [tool: uv workspace + mise `config_roots` glob]
- `backend/shared/` holds only `platform` (import name `capstone_platform`) and `contracts`.
  *Why:* no shared kernel; `platform` would shadow the standard library module. [review]
- A context `core` has exactly the layers `domain`, `application`, `adapters`; entrypoints live in deployable packages.
  *Why:* see `docs/adr/0001-repo-structure-by-language-with-context-deployables.md`. [review]
- One deployable package per distinct dependency set, not one per Lambda.
  *Why:* each zip holds only its own dependency closure. [review]
- Every package answers to the shared task names `fmt`, `lint`, `typecheck`, `test`, `build`, `check`; a package's `mise.toml` only lists the tasks that apply to it.
  *Why:* `mise run --affected //...:<task>` works the same everywhere. [tool: `[monorepo.task_defaults]`]

## Python

- Code passes `ruff check` and `ruff format --check` with the root `ruff.toml`, the only Ruff config.
  *Why:* one style and one rule set across packages. [tool: Ruff in `check` and prek]
- Ruff selects exactly the agreed stable codes `E W F I N UP B A C4 C90 DTZ T20 PT RET SIM TID TC ARG PTH ERA PL RUF ASYNC S BLE TRY EM G FBT PERF D ANN PGH`, never `ALL`, never `preview`.
  *Why:* explicit stable codes mean a Ruff upgrade never changes the rules silently. [tool: config guard]
- The only per-file ignore is `S101` in `backend/*/*/tests/**`; no `ignore`/`extend-ignore`; no nested `ruff.toml` or `[tool.ruff]`.
  *Why:* every other exception is an inline, expiring suppression that review can see. [tool: config guard]
- Line length 88; Google-style docstrings on public modules, classes and functions (tests included); `_internal/` and `_`-prefixed modules are exempt.
  *Why:* docstrings say *what* and *why* at the interface; types already say the rest. [tool: Ruff `D`, config guard]
- Complexity limits stay at Ruff's defaults and fail the build: `C901` (10), `PLR0911` (6 returns), `PLR0912` (12 branches), `PLR0915` (50 statements). No module-length cap.
  *Why:* small functions without pushing shallow module splits (#38). [tool: Ruff, config guard]
- Never import `anyio`, Powertools `Tracer`/`aws_lambda_powertools.tracing` or `aws_xray_sdk`.
  *Why:* stdlib asyncio is the house async API; tracing is OpenTelemetry. [tool: Ruff `TID251`]
- No `unittest.mock`; use an in-memory fake. An unavoidable third-party edge may suppress `TID251` inline with its reason.
  *Why:* mocks drift from real behaviour; fakes are shared and kept honest (#33). [tool: Ruff `TID251` + suppression guard]
- ty passes with every rule an error (`ty.toml`: `[rules] all = "error"`, no overrides, no nested ty config).
  *Why:* type errors block the build, not just the editor. [tool: ty in `typecheck`, prek, config guard]
- Every inline suppression names its rule, a reason and an expiry date: `# noqa: S603 -- <why> (expires YYYY-MM-DD)`, same for `# ty: ignore[<rule>]`. It is valid through that date. Blanket `# noqa`/`# type: ignore` are banned.
  *Why:* exceptions can't become permanent; renewing one is a visible decision. [tool: suppression guard, Ruff `PGH`, `RUF100`]
- Every tool is pinned to an exact version in `mise.toml` or `uv.lock`.
  *Why:* local machines and CI run the same binaries. [review]
- Fallback if ty fails us: Pyrefly. [review]

## TypeScript

<!-- Filled by the frontend gates ticket. -->

## IaC

<!-- Filled by the IaC gates ticket. -->

## Security

<!-- Filled by the security gates ticket. -->

## Testing

- A gate counts only once a planted-violation fixture proves it fails and names the rule.
  *Why:* a gate that can't fail is decoration. [tool: `repo-checks` planted-violation suite]

## Contracts

<!-- Filled by the contracts ticket. -->

## Cost

<!-- Filled by the cost and review-rules tickets. -->
