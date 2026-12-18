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

- Code passes `ruff check` and `ruff format --check` with the root config.
  *Why:* one style and one rule set across packages. [tool: Ruff in `check` and prek]
- Every tool is pinned to an exact version in `mise.toml` or `uv.lock`.
  *Why:* local machines and CI run the same binaries. [review]

## TypeScript

<!-- Filled by the frontend gates ticket. -->

## IaC

<!-- Filled by the IaC gates ticket. -->

## Security

<!-- Filled by the security gates ticket. -->

## Testing

- A gate counts only once a planted-violation fixture proves it fails and names the rule.
  *Why:* a gate that can't fail is decoration. [tool: `repo-checks` planted-violation suite]
- Unmarked tests are `unit` (1 s, loopback only); any other test carries exactly one of `integration`, `cloud`, `eval`.
  *Why:* `mise run test` / `test:cloud` select tiers by marker, so a test's tier must be unambiguous. [tool: root `conftest.py`, `--strict-markers`]
- Outside `cloud`, tests see only dummy AWS credentials and a local endpoint; adapter tests use the `moto` fixture, never `mock_aws` patching.
  *Why:* a unit test must never reach real AWS. [tool: root `conftest.py` credential guard]
- `domain` + `application` keep ≥ 95 % branch coverage per package at `unit`.
  *Why:* the functional core is where behaviour lives. [tool: `mise run :coverage`]

## Contracts

<!-- Filled by the contracts ticket. -->

## Cost

<!-- Filled by the cost and review-rules tickets. -->
