# PROTOTYPE, throwaway: repo shape B, by context

Throwaway skeleton for [Prototype the repo structure: by language, by context, apps/packages](https://github.com/hslev/aws-learning-journey/issues/30). It is never merged; it exists to compare repo shapes.

## Layout

```
contexts/
  claims-handling/
    service/              claims_handling: entrypoints → adapters → application → domain
    infra/                this context's OpenTofu stack
shared/
  platform/  contracts/   Python libs
  api-client/             TS lib
frontend/web/             one shadcn app for both contexts
infra/                    bootstrap + foundation stacks still need a home
```

The top level splits by bounded context; the backend service and its infra live together.

## Run it

```sh
mise trust && mise install
uv sync --all-packages && bun install
mise run test                 # every package, from the root
mise run lint                 # ruff + depcruise + import-linter boundaries
mise run //contexts/claims-handling/service:package   # Lambda zip
(cd contexts/claims-handling/service && mise run :test)     # same tasks from inside a package
mise run --affected --affected-base HEAD --affected-explain --dry-run '//...:test'
```

## Pros

- A context's backend and its infra sit side by side, so the context's footprint is visible in one folder.
- Adding a context means adding one folder.

## Cons

- **Conflicts with the decided OpenTofu structure.** Bootstrap and foundation stacks still need a root `infra/`, so infra ends up split between the root and every context.
- **Colocation is only partial:** the frontend is one app with feature folders per context, so Claims UI code can't live under `contexts/claims-handling`.
- `--affected` has no link from a context's `infra/` to its `service/`: an infra change doesn't select the service, and it counts as the root project.
- `shared/` mixes Python and TS, so uv and bun need explicit member lists instead of globs.
- Same deployable problem as A: one zip per context.
- An extra `service/` level, and two-level `config_roots` (`contexts/*/*`).

## Findings that apply to every shape

- **Lambda zip.** `uv export --no-editable --package <member>` lists sibling workspace members correctly. But `uv pip install --target` re-resolves each member's `[tool.uv.sources]` and installs the siblings *editable* (`.pth` files pointing at absolute paths on the build machine), unless you pass `--no-deps`. Run the install from `$MISE_MONOREPO_ROOT`, because exported member paths are relative to the root. Verify a zip with an isolated interpreter (`python -I`, only the zip dir on the path), never with the dev venv.
- **import-linter** needs every `tests/` dir on `PYTHONPATH` (the `*_tests` root packages) and `include_external_packages = true` when it forbids `boto3`.
- **dependency-cruiser** needs `typescript` installed or it cruises 0 modules. Following bun's isolated workspace symlinks needs `preserveSymlinks: false` plus `enhancedResolveOptions` (`exportsFields`, `conditionNames`, `.ts` extensions).
- **`mise run --affected`** follows uv and bun manifests exactly: a changed package selects itself plus its transitive dependents. Files in folders with no manifest (e.g. `infra/`) count as the *root* project, which marks a root aggregate task as affected, and that aggregate depends on everything. Name the root aggregate `check` and have CI call `//...:<task>`. Put flags before the task name, or mise forwards them to the task.
- A package named `platform` shadows the standard library's `platform` module, so the import name is `capstone_platform`.
