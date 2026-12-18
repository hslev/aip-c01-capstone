# PROTOTYPE, throwaway: repo shape D, by language with per-context deployables

Throwaway skeleton for [Prototype the repo structure: by language, by context, apps/packages](https://github.com/hslev/aws-learning-journey/issues/30). It is never merged; it exists to compare repo shapes. This shape came out of the review of A–C: keep A's language split and central infra, and give deployables their own packages *inside* their context.

## Layout

```
backend/                          uv workspace members (backend/*/*)
  claims-handling/
    core/                         claims_handling: adapters → application → domain (exhaustive)
    intake-lambda/                claims_handling_intake: handler + composition root
    agent/                        claims_handling_agent: Strands agent + tools (attrs stands in for strands-agents)
  shared/
    platform/  contracts/
frontend/
  web/  api-client/
infra/                            central OpenTofu stacks
```

**Grouping rule (decided while reviewing this prototype):** add one deployable package per *distinct dependency set*, not one per Lambda. Deployables with the same dependencies (e.g. Step Functions task Lambdas) share one package with several handlers, e.g. `claims-handling/workflow-tasks`. The prototype shows two packages: intake and agent.

## Run it

```sh
mise trust && mise install
uv sync --all-packages && bun install
mise run test                 # every package, from the root
mise run lint                 # ruff + depcruise + import-linter boundaries
mise run //backend/claims-handling/intake-lambda:smoke   # zip + isolated import check
(cd backend/claims-handling/agent && mise run :test)     # same tasks from inside a package
mise run --affected --affected-base HEAD --affected-explain --dry-run '//...:test'
```

## Boundary rules (import-linter)

- `core` layers `adapters → application → domain` with `exhaustive = true`.
- The deployables are a layer above `claims_handling` and independent of each other (`intake | agent`; `:` would let them import each other).
- Deployables never import `claims_handling.domain` directly (`allow_indirect_imports`).

## Pros

- **Per-deployable zips:** the intake zip has no agent dependencies, the agent zip has them, and both pass an isolated import check.
- **A context stays in one folder**, and the folder tree shows its deployables.
- `exhaustive` still holds on `core`; the rules for deployables are explicit and fail on planted violations.
- `--affected`: a `core` change selects every deployable in that context; a change to one deployable selects only that one.
- Fits the central `infra/` and keeps A's simple globs (`backend/*/*` for uv members, `config_roots` and the test path).

## Cons

- More packages than A: each deployable needs a `pyproject.toml` and a `mise.toml` (kept small by the grouping rule).
- Each new deployable must be added by hand to import-linter's `root_packages` and to the "deployables" layer.
- One folder level deeper than A.
- A context's frontend and infra still live outside it, as in A.

## Findings that apply to every shape

- **Lambda zip.** `uv export --no-editable --package <member>` lists sibling workspace members correctly. But `uv pip install --target` re-resolves each member's `[tool.uv.sources]` and installs the siblings *editable* (`.pth` files pointing at absolute paths on the build machine), unless you pass `--no-deps`. Run the install from `$MISE_MONOREPO_ROOT`, because exported member paths are relative to the root. Verify a zip with an isolated interpreter (`python -I`, only the zip dir on the path), never with the dev venv.
- **import-linter** needs every `tests/` dir on `PYTHONPATH` (the `*_tests` root packages) and `include_external_packages = true` when it forbids `boto3`.
- **dependency-cruiser** needs `typescript` installed or it cruises 0 modules. Following bun's isolated workspace symlinks needs `preserveSymlinks: false` plus `enhancedResolveOptions` (`exportsFields`, `conditionNames`, `.ts` extensions).
- **`mise run --affected`** follows uv and bun manifests exactly: a changed package selects itself plus its transitive dependents. Files in folders with no manifest (e.g. `infra/`) count as the *root* project, which marks a root aggregate task as affected, and that aggregate depends on everything. Name the root aggregate `check` and have CI call `//...:<task>`. Put flags before the task name, or mise forwards them to the task.
- A package named `platform` shadows the standard library's `platform` module, so the import name is `capstone_platform`.
