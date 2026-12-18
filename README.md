# PROTOTYPE, throwaway: repo shape A, by language

Throwaway skeleton for [Prototype the repo structure: by language, by context, apps/packages](https://github.com/hslev/aws-learning-journey/issues/30). It is never merged; it exists to compare repo shapes. The code is a minimal stand-in: one context (Claims Handling), a Lambda handler, a TS web app.

## Layout

```
backend/                  uv workspace members (backend/*)
  claims-handling/        claims_handling: entrypoints → adapters → application → domain
  platform/               capstone_platform: technical code, no domain terms
  contracts/              published language (ClaimSettled)
frontend/                 bun workspace (frontend/*)
  web/                    shadcn app, feature folders per context
  api-client/             shared TS lib (workspace:*)
infra/                    central OpenTofu stacks
```

The top level splits by language. Each context is one Python package, and the Lambda zip is that package plus its workspace libraries.

## Run it

```sh
mise trust && mise install
uv sync --all-packages && bun install
mise run test                 # every package, from the root
mise run lint                 # ruff + depcruise + import-linter boundaries
mise run //backend/claims-handling:package   # Lambda zip
(cd backend/claims-handling && mise run :test)     # same tasks from inside a package
mise run --affected --affected-base HEAD --affected-explain --dry-run '//...:test'
```

## Pros

- Simplest glue: one glob per language (`backend/*` for uv, `frontend/*` for bun). No exclude lists, no explicit member lists.
- Matches the decided module architecture exactly: the four layers live inside the context package, enforced with `exhaustive = true`.
- Matches the decided central `infra/` (bootstrap, foundation, one stack per context).
- Predictable paths: an agent can work out where any context lives.

## Cons

- **A deployable is not its own unit.** Packaging a context zips *every* handler with *every* dependency, so the Strands/agent dependencies end up in small task Lambdas too: bigger zips, slower cold starts.
- One context is spread over three places (`backend/<ctx>`, `frontend/web/src/<ctx>`, `infra/stacks/<ctx>`).
- The folder tree doesn't show what gets deployed.

## Findings that apply to every shape

- **Lambda zip.** `uv export --no-editable --package <member>` lists sibling workspace members correctly. But `uv pip install --target` re-resolves each member's `[tool.uv.sources]` and installs the siblings *editable* (`.pth` files pointing at absolute paths on the build machine), unless you pass `--no-deps`. Run the install from `$MISE_MONOREPO_ROOT`, because exported member paths are relative to the root. Verify a zip with an isolated interpreter (`python -I`, only the zip dir on the path), never with the dev venv.
- **import-linter** needs every `tests/` dir on `PYTHONPATH` (the `*_tests` root packages) and `include_external_packages = true` when it forbids `boto3`.
- **dependency-cruiser** needs `typescript` installed or it cruises 0 modules. Following bun's isolated workspace symlinks needs `preserveSymlinks: false` plus `enhancedResolveOptions` (`exportsFields`, `conditionNames`, `.ts` extensions).
- **`mise run --affected`** follows uv and bun manifests exactly: a changed package selects itself plus its transitive dependents. Files in folders with no manifest (e.g. `infra/`) count as the *root* project, which marks a root aggregate task as affected, and that aggregate depends on everything. Name the root aggregate `check` and have CI call `//...:<task>`. Put flags before the task name, or mise forwards them to the task.
- A package named `platform` shadows the standard library's `platform` module, so the import name is `capstone_platform`.
