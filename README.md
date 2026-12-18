# PROTOTYPE, throwaway: repo shape C, apps/packages

Throwaway skeleton for [Prototype the repo structure: by language, by context, apps/packages](https://github.com/hslev/aws-learning-journey/issues/30). It is never merged; it exists to compare repo shapes.

## Layout

```
apps/                          deployables
  claims-handling-lambda/      claims_handling_lambda: the handler (entrypoints layer)
  web/                         shadcn app
packages/                      libraries
  claims-handling/             claims_handling: adapters → application → domain
  platform/  contracts/        Python libs
  api-client/                  TS lib
infra/                         central OpenTofu stacks
```

The top level splits deployables from libraries, in the Turborepo/Nx style.

## Run it

```sh
mise trust && mise install
uv sync --all-packages && bun install
mise run test                 # every package, from the root
mise run lint                 # ruff + depcruise + import-linter boundaries
mise run //apps/claims-handling-lambda:package   # Lambda zip
(cd apps/claims-handling-lambda && mise run :test)     # same tasks from inside a package
mise run --affected --affected-base HEAD --affected-explain --dry-run '//...:test'
```

## Pros

- Every deployable is its own package with its own dependency closure, so zips hold only what that deployable needs.
- The `apps/` listing shows at a glance what gets deployed.
- Fits the central `infra/`.

## Cons

- **Breaks the decided module architecture:** a context's entrypoints layer moves out of the context into `apps/`. The layers contract spans packages, so it can't use `containers`/`exhaustive`, and following one flow means jumping app → package.
- **Shallow apps:** each app is a `pyproject.toml` plus a few-line handler. Many Lambdas means many near-empty packages, and nothing groups them by context.
- Mixed languages in `apps/*` and `packages/*`: uv needs an `exclude` list that every new TS package must update.

## Findings that apply to every shape

- **Lambda zip.** `uv export --no-editable --package <member>` lists sibling workspace members correctly. But `uv pip install --target` re-resolves each member's `[tool.uv.sources]` and installs the siblings *editable* (`.pth` files pointing at absolute paths on the build machine), unless you pass `--no-deps`. Run the install from `$MISE_MONOREPO_ROOT`, because exported member paths are relative to the root. Verify a zip with an isolated interpreter (`python -I`, only the zip dir on the path), never with the dev venv.
- **import-linter** needs every `tests/` dir on `PYTHONPATH` (the `*_tests` root packages) and `include_external_packages = true` when it forbids `boto3`.
- **dependency-cruiser** needs `typescript` installed or it cruises 0 modules. Following bun's isolated workspace symlinks needs `preserveSymlinks: false` plus `enhancedResolveOptions` (`exportsFields`, `conditionNames`, `.ts` extensions).
- **`mise run --affected`** follows uv and bun manifests exactly: a changed package selects itself plus its transitive dependents. Files in folders with no manifest (e.g. `infra/`) count as the *root* project, which marks a root aggregate task as affected, and that aggregate depends on everything. Name the root aggregate `check` and have CI call `//...:<task>`. Put flags before the task name, or mise forwards them to the task.
- A package named `platform` shadows the standard library's `platform` module, so the import name is `capstone_platform`.
