# backend/

Every package sits at exactly `backend/<group>/<package>`: uv members, mise `config_roots`, pytest and import-linter paths each match one glob (`backend/*/*`), so a package at any other depth is silently skipped by every gate.

Before writing Python: `CODING_STANDARDS.md` beside this file.

`backend/shared/platform` imports as `capstone_platform` (`platform` shadows the standard library).

## Add a package (context, deployable or tool)

1. Create `backend/<group>/<package>/` with `pyproject.toml` (`version` = the root `VERSION`, or `check-versions` fails), `src/<import_name>/` and `tests/<import_name>_tests/`; copy an existing package's layout.
2. In its `mise.toml`, list a stub for each task it supports (`lint = {}`, `typecheck = {}`, `test = {}`, `check = {}`, ...): root `task_defaults` give bodies but create no tasks. List `test` only once tests exist (pytest exits 5 on none), `coverage` only if it has `domain`/`application`.
3. Root `pyproject.toml` `[tool.importlinter]`: add `<import_name>` and `<import_name>_tests` to `root_packages`, plus to every contract that names its siblings. A deployable also joins the deployables layer (commented template there).
4. Deployable: one package per distinct dependency set, not per Lambda; its `build` task writes `dist/<package>.zip` holding only its own dependency closure (`docs/adr/0001-*`).
5. `mise run --affected //...:check` passes.
