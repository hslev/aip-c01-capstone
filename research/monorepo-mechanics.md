# uv + bun + mise monorepo mechanics, tasks and per-package env

Research for [#21](https://github.com/hslev/aws-learning-journey/issues/21) (map [#20](https://github.com/hslev/aws-learning-journey/issues/20)). Researched 2026-12-17 against current official docs.

## TL;DR

- **Three package managers sit side by side at the root, each with one lockfile**: a uv workspace (`pyproject.toml` + `uv.lock`), a bun workspace (`package.json` + `bun.lock`), and mise (`mise.toml`) on top owning tool versions, env and tasks. They don't collide: uv globs `pyproject.toml` dirs, bun globs `package.json` dirs.
- **mise monorepo mode is the orchestrator.** `monorepo_root = true` + `[monorepo] config_roots = [...]` in the root `mise.toml`; tasks addressed as `//path:task`, `:task`, with `...`/`*`/`**` wildcards. Not labelled experimental. It also builds a **workspace project graph from uv and Node manifests** and supports `mise run --affected`, `depends = ["^build"]` (upstream first), and `[monorepo.task_defaults.<name>]` so a task convention is defined once.
- **Env layering**: global -> root `mise.toml` -> config-root `mise.toml` -> task `env`; profiles via `MISE_ENV` (`mise.{env}.toml`), `mise.local.toml` for untracked overrides. Secrets: SOPS+age via `_.file` (stable), or fnox (experimental; 1Password / AWS Secrets Manager / KMS). Note: artifact-cached tasks can't receive `secrets`.
- **Agents**: monorepo.tools/ai's advice is Nx-flavoured but maps onto mise: expose the graph (`mise tasks graph --json`), affected-only runs, boundary lint, consistent per-project task names. Nested `AGENTS.md` is the cross-tool convention, but **this repo has a root `CLAUDE.md`, so Claude Code by default will not read nested `AGENTS.md`**; use a sibling `CLAUDE.md` containing `@AGENTS.md` (or switch the setting).

## 1. Workspace mechanics

### uv workspace
Source: <https://docs.astral.sh/uv/concepts/projects/workspaces/>, <https://docs.astral.sh/uv/reference/cli/>

- Root `pyproject.toml` declares `[tool.uv.workspace] members = ["contexts/*/..."]`, optional `exclude`. Each member dir needs a `pyproject.toml`. The root is itself a member.
- **One `uv.lock` for the whole workspace**; `uv lock` resolves all members together, so all members share a consistent dependency set.
- Member-to-member deps: list in `dependencies` and add `[tool.uv.sources] pkg = { workspace = true }`. Inter-member deps are editable. Root `tool.uv.sources` apply to all members unless overridden.
- Each member keeps **its own `dependencies`** in its `pyproject.toml` (per-member deps), but they resolve into one lock and one root `.venv`.
- Targeting: `uv run --package X`, `uv sync --package X`, `uv sync --all-packages`, `uv export --package X`, `uv build --package X` all work from any directory.
- **Limitations**: single `requires-python` (intersection of all members); not suited to members with conflicting requirements or needing separate venvs (use path deps then, at the cost of `--package`); **no import isolation** - uv cannot stop member A importing a dep only declared by member B (relevant to the "enforced dependency graph" preference: needs a separate checker such as import-linter/Tach).
- **Workspace vs path deps** (docs' rule): workspace for interconnected packages developed together; path deps (`{ path = ... }`) when members conflict or need their own environment.

### bun workspace
Source: <https://bun.com/guides/install/workspaces>, <https://bun.com/docs/pm/filter>, <https://bun.com/docs/pm/catalogs>

- Root `package.json`: `"private": true`, `"workspaces": ["apps/*", "packages/*"]` (globs). Root should carry no dependency fields.
- Inter-package deps: `"stuff-a": "workspace:*"`. `bun install` at the root installs all; one root lockfile. New workspaces use **isolated installs** by default (`--linker hoisted` to hoist).
- `bun --filter <pattern> <script>`: name, `./path/*` patterns, dependency relations (`foo...`, `...foo`, `^`), `!` exclude; runs in dependency order; `--parallel`/`--sequential`.
- **Catalogs**: `catalog` / `catalogs` in root `workspaces` object; packages reference `"catalog:"` / `"catalog:<name>"` to pin a version once.

### Coexistence at the root
- Root holds `pyproject.toml` (+`uv.lock`), `package.json` (+`bun.lock`), `mise.toml`. Globs don't overlap as long as Python packages have no `package.json` and TS packages no `pyproject.toml`.
- mise pins `python`, `uv`, `bun`, `opentofu`/`terraform` versions. mise<->uv bridge: `[settings] python.uv_venv_auto = "source"` (or `"create|source"`) activates uv's `.venv`; only activates once `uv.lock` exists ([mise Python cookbook](https://mise.jdx.dev/mise-cookbook/python.html)). `mise sync python --uv` shares interpreters.

## 2. mise monorepo tasks
Sources: <https://mise.jdx.dev/tasks/monorepo.html>, <https://mise.jdx.dev/tasks/workspace-graph.html>, <https://mise.jdx.dev/tasks/running-tasks.html>, <https://mise.jdx.dev/tasks/caching.html>

**Enabling.** Root `mise.toml`:
```toml
monorepo_root = true
[monorepo]
config_roots = ["contexts/*/*", "apps/*", "infra"]   # single-level globs only; no **, no .., no absolute
```
Without `config_roots` mise walks the filesystem; that automatic discovery is **deprecated**. Not labelled experimental (the old `experimental_monorepo_root` flag is not mentioned in current docs). `[monorepo.path_aliases]` gives short names (`//claims:test`).

**Addressing / running.**
- `//contexts/claims/api:test` absolute from root; `:test` = nearest enclosing config root; bare `test` inside a config root resolves like `:test`.
- Wildcards: `...` across directories (`//contexts/...:test`), `*` within one `:` segment, `**` across segments. Shell globs like `//apps/*:build` unsupported.
- From root: `mise run //apps/web:build`; inside a package: `mise :build`. Either way the task runs with that project's tools and env.
- Discovery: `mise tasks` (current root + above), `mise tasks --all` (whole monorepo).
- Tasks get `MISE_MONOREPO_ROOT` and `MISE_PROJECT_ROOT`.

**Dependencies.** `depends = ["//libs/shared:build", ":lint"]`; `./...` prefix relative to declaring project. Workspace graph adds `depends = ["^build"]` = run `build` in every upstream project first.

**Workspace project graph.** mise infers projects and edges from uv (`[tool.uv.sources]` workspace/path entries) and Node.js (`dependencies` etc. naming workspace packages) manifests; a project doesn't need its own `mise.toml` to appear. It can **import Node package scripts as tasks**. Inspect with `mise tasks graph [--explain|--json]`. Correct edges with `[monorepo.projects."<id>"] depends_add/depends_remove/...`.

**Shared conventions once.** `[monorepo.task_defaults.<name>]` in the root fills unset fields (`sources`, `outputs`, `cache`, `env`, `depends`) for every project's task of that name; task templates also exist ([templates](https://mise.jdx.dev/tasks/templates.html)).

**Caching.**
- Stable: `sources`/`outputs` freshness (mtime; `task.source_freshness_hash_contents` switches to BLAKE3). `--force` to override.
- Experimental artifact cache: `cache = { enabled = true }`, local `$MISE_CACHE_DIR/task-artifacts/v2`, optional remote cache shared CI<->dev; key covers sources, task def, tool versions, OS/arch, declared env. **Tasks receiving `secrets` are never cached.**
- Parallelism `-j N` / `MISE_JOBS`.

**Affected-only.** `mise run --affected <task>`: selects the owning project of each changed file, projects whose config includes it, and **all transitive dependents** via the graph. `--affected-base/--affected-head`, `--affected-json` (agent-friendly), `--affected-explain --dry-run`, `monorepo.affected_ignore` for docs. Tasks without `sources` run whenever anything changed.

**Lockfile.** `[monorepo] lockfile = true` consolidates `mise.lock` at the root.

**Trust caveat.** Trusting the root trusts every config under it (normal mode). Nested `monorepo_root` (e.g. a git worktree inside `.claude/worktrees/`) wins for tasks; enclosing config still supplies tools/env - relevant because this repo's agents work in nested worktrees.

### Suggested task naming (derived, not from docs)
Per config root, same names everywhere so `//...:<name>` and `--affected` work uniformly, defaults in `[monorepo.task_defaults]`:
- Housekeeping: `fmt`, `lint`, `typecheck`, `test`, `clean` (+ root aggregate `check` = `depends` on `//...:fmt` etc.).
- Build/deploy: `build` (Lambda zip / frontend bundle), `package`, `plan` / `apply` in the infra root(s), `deploy` for AgentCore.
- Use `:` namespacing for variants (`test:unit`, `test:integration`), matching the `*`/`**` segment wildcards.

### Lambda packaging from a uv workspace
Source: <https://docs.astral.sh/uv/guides/integration/aws-lambda/>
`uv export --frozen --no-dev --no-editable [--package X] -o requirements.txt` then `uv pip install --no-installer-metadata --no-compile-bytecode --python-platform aarch64-manylinux2014 --python 3.13 --target build/pkg -r requirements.txt`, zip with `-X`. Layers use `--prefix`. The zip section doesn't show workspace-member handling explicitly; the Docker section keeps members emitted (no `--no-emit-workspace`), so `--no-editable` export of a member should install sibling members as real packages - verify in the build slice. Wrap as a `build` task with `sources`/`outputs` for freshness.

## 3. Environment variables
Sources: <https://mise.jdx.dev/environments/>, <https://mise.jdx.dev/environments/secrets/>

- **Layering**: configs above the config root -> config root's `mise.toml` -> task `env`; later wins. So a service-scoped var lives in that package's `mise.toml` `[env]`; a single-task var in the task's `env`. `NAME = false` unsets an inherited var.
- **Profiles**: `MISE_ENV=dev|ci|sandbox` selects `mise.{env}.toml`. Precedence: `mise.toml` < `mise.{env}.toml` < `mise.local.toml` < `mise.{env}.local.toml`. `MISE_*` vars must come from the shell/CI, not `[env]`.
- **Files**: `_.file = ".env"` (dotenv; also json/yaml/toml), globs, `redact = true`, `find_up = true`. `required = true` (or a help string) fails `mise run`/`exec`/`env` if missing. `_.path` for PATH, `_.source` for scripts. `tools = true` defers resolution until after tools load.
- **Secrets options**: (1) fnox (**experimental**, recommended by mise): providers incl. 1Password, AWS Secrets Manager, AWS KMS; per-task `secrets = [...]` so only listing tasks receive them; SSM Parameter Store not listed. (2) SOPS-encrypted `.env.{json,yaml,toml}` via `_.file` with age (stable). (3) age-encrypted values inline (experimental). (4) gitignored `mise.local.toml`/`.env`. Redaction (`redactions = ["*_TOKEN"]`) masks `mise run` output only, not `mise exec`/`mise env`.
- **CI**: `jdx/mise-action` installs tools and registers GitHub masks; `mise env --json|--dotenv` exports the resolved env; set `MISE_ENV=ci` in the workflow.
- For AWS creds specifically, prefer no secrets in mise at all: `AWS_PROFILE` (SSO) locally and GitHub OIDC in CI; mise only carries non-secret config (region, stage, Floci endpoint URL).

## 4. Agent guidance

**monorepo.tools/ai** (<https://monorepo.tools/ai>, written by the Nx team, so Nx-centric): expose the project graph so agents don't grep; one consistent per-project metadata interface (tasks, cache inputs/outputs); domain tags as an architecture map, explore top-down; affected-only + caching for fast feedback; enforce boundaries with lint so violations surface early; generators over hand-written boilerplate; structured JSON CLI output; skills + MCP for workflows. It does **not** mention AGENTS.md. mise equivalents: `mise tasks graph --json`, `mise tasks --all`, `mise run --affected --affected-json`, uniform task names via `task_defaults`.

**AGENTS.md** (<https://agents.md/>): put one in each package; "the closest AGENTS.md to the edited file wins"; content = overview, build/test commands, style, testing, security.

**Claude Code specifics** (<https://code.claude.com/docs/en/memory>): nested `CLAUDE.md` loads on demand when Claude touches a file in that subdirectory. `AGENTS.md` is read natively (v2.1.277+) **only when no `CLAUDE.md`/`CLAUDE.local.md` exists in the working dir or above** (default `claude-md-or-agents-md`). This repo already has a root `CLAUDE.md`, so nested `AGENTS.md` files would be **ignored by default**. Options: (a) per package, `AGENTS.md` + sibling `CLAUDE.md` containing `@AGENTS.md` (docs' "share one file" pattern); (b) rename root to `AGENTS.md` and drop `CLAUDE.md`; (c) user-level setting `claude-md-and-agents-md` (can't be set in project settings, so not repo-enforceable). `.claude/rules/` with path scoping is another lever.

## Recommendation

1. Root: uv workspace (all Python members, one `uv.lock`, one `requires-python`), bun workspace (frontend + TS libs, `workspace:*`, catalogs for shared versions), mise `monorepo_root = true` with explicit `config_roots`; `[monorepo] lockfile = true`.
2. One `mise.toml` per deployable/package config root with its `[env]` and tasks; shared task shapes (`fmt lint typecheck test clean build`) in `[monorepo.task_defaults]`; root `check` aggregate; CI and agents run `mise run --affected <task>`.
3. Env: non-secret config in `[env]` per package; `MISE_ENV` profiles (`local`, `ci`, `sandbox`); untracked `mise.local.toml`; AWS auth via SSO/OIDC, not env secrets; SOPS+age only if a real non-AWS secret appears (fnox if accepting experimental).
4. Agents: nested `AGENTS.md` per context/package with a `CLAUDE.md` `@AGENTS.md` shim (or move root to `AGENTS.md`); point agents at `mise tasks graph --json` and `--affected-json`.
5. Python boundaries need a separate tool (uv has no import isolation) - feeds the dependency-graph enforcement ticket.

## Open questions surfaced
- Root instruction file: keep `CLAUDE.md` + per-package shims, or convert root to `AGENTS.md`? (Affects every nested guide.)
- Single `requires-python` across all Python members: acceptable for Lambda + AgentCore runtimes, or does any member need a different Python (forcing path deps / separate workspace)?
- Experimental mise features (artifact cache, fnox): allowed under "modern tooling first", or stable-only?
