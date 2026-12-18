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
  *Why:* see `docs/adr/0001-repo-structure-by-language-with-context-deployables.md`. [tool: import-linter `exhaustive` layers]

### Import boundaries (Python)

Each rule below is an import-linter contract in the root `pyproject.toml`, named as quoted; `mise run lint-imports` runs them all, from `check` and prek.

- "Context core layers point inward": in a context `core`, `adapters` → `application` → `domain` only, and no other top-level folders (`exhaustive`).
  *Why:* the domain stays a functional core that knows nothing of I/O or delivery. [tool: import-linter]
- "Contexts are independent": `claims_handling` and `portfolio_analytics` never import each other.
  *Why:* no shared kernel; contexts talk only through `contracts` events. [tool: import-linter]
- "Private modules are imported only from their own package": `_internal/` and `_`-prefixed modules are imported only from inside their parent package; a module's interface is its `__init__.py` (with `__all__`) and its non-underscore root files.
  *Why:* deep modules: callers depend on the interface, so the implementation can change freely. [tool: import-linter]
- Tests are in scope: each package's tests are a uniquely named root package (`<import_name>_tests`), so the rules above apply to them; a test of an internal seam is colocated in the module (`_internal/test_*.py`), never an exemption.
  *Why:* tests that reach internals break on every refactor. [tool: import-linter]
- "Sibling modules form no cycles": sibling modules within any package never import each other in a cycle.
  *Why:* a cycle means two modules are really one; split or merge them. [tool: import-linter]
- "Domain stays free of I/O and framework libraries": `domain` never imports `boto3`, `botocore`, `pydantic`, `strands` or `aws_lambda_powertools`; "Application layer does not use pydantic".
  *Why:* the domain is pure and synchronous; validation libraries belong at the edges. [tool: import-linter]
- "Only adapters and entrypoints import contracts and capstone_platform"; "Shared packages never import a context"; "capstone_platform never imports contracts".
  *Why:* published language and technical helpers stay at the edges and never grow domain knowledge. [tool: import-linter]
- Deployables sit in a layer above their context's `core` as independent siblings and never import `<ctx>.domain` directly; each new deployable adds itself to `root_packages` and those contracts (template in the root `pyproject.toml`).
  *Why:* entrypoints call use cases, so domain changes don't ripple into handlers. [review until the first deployable exists, then tool: import-linter]
- Tooling (`evals`, `claimgen`) never imports a context or deployable, and contexts and deployables never import tooling; `evals` and `claimgen` are independent; `claimgen` never imports `contracts`.
  *Why:* evals measure what is deployed (black-box), and claimgen's Source Record stays its own model. [tool: import-linter]
- No baseline: `ignore_imports` starts empty, each entry carries an inline comment saying why, and `unmatched_ignore_imports_alerting = "error"` fails stale entries.
  *Why:* exceptions stay visible and die with the code that needed them. [tool: import-linter]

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

## Contracts

<!-- Filled by the contracts ticket. -->

## Cost

<!-- Filled by the cost and review-rules tickets. -->
