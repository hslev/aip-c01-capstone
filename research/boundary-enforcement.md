# Dependency-boundary enforcement for TypeScript and Python

Research for [#22](https://github.com/hslev/aws-learning-journey/issues/22) (child of map [#20](https://github.com/hslev/aws-learning-journey/issues/20)). Checked 2026-12-17.

**Question.** Which tools enforce deep modules and a clean dependency graph in the capstone monorepo (Python/uv, TypeScript/bun), and what do their rules look like?

## TL;DR

| Need | TypeScript | Python |
|---|---|---|
| Primary tool | **dependency-cruiser** 18.9.x | **import-linter** 2.18 |
| Deep-module surface (public entry points only) | path rules with `$1` group matching (reference config) | `private_modules` contract (underscore-prefixed internals) |
| Context independence | `forbidden` rule, `from` context `$1` → other context | `independence` contract |
| Layers | `forbidden` rules per direction (or `allowed` allowlist) | `layers` contract with `containers` + `exhaustive` |
| Cycle ban | `circular: true` (runtime-only via `viaOnly`) | `acyclic_siblings` contract (and `layers`/`independence` imply direction) |
| Ratchet for legacy violations | `--baseline` + `--baseline-mode shrink-only` | `ignored_imports` + `unmatched_ignored_imports_alerting` |
| Fast editor-time complement | Biome `noImportCycles` / `noPrivateImports`; package.json `exports` | ruff `TID251` banned-api; `PLC2701` (preview) |
| Runner-up | eslint-plugin-boundaries (needs ESLint, or Oxlint JS plugins in alpha) | **Tach** (Rust, best "public interface" model, but maintenance history) |

Recommendation: **dependency-cruiser + import-linter**, both run from prek and CI. Both are actively maintained, both express all four rule kinds (surface, independence, layers, cycles), and both have a ratchet. Tach is the only real challenger on the Python side; it loses on maintenance risk, not on capability.

## TypeScript

### dependency-cruiser (recommended)

- **Status.** v18.9.1 released 2026-12-08; repo pushed 2026-12-15, ~7.5k stars ([releases](https://github.com/sverweij/dependency-cruiser/releases)). v18.8.0 added support for the TypeScript 7.1 native compiler; v18.8.0 and v18.9.1 rewrote cycle detection (strongly-connected components, O(V+E) traversals) and v18.9.0 cut memory use ([releases](https://github.com/sverweij/dependency-cruiser/releases)). Releases do not mention bun; it is a Node CLI, run via `bunx depcruise`.
- **Rule model** ([rules reference](https://github.com/sverweij/dependency-cruiser/blob/main/doc/rules-reference.md)):
  - `forbidden` (blocklist), `allowed` (allowlist; misses report `not-in-allowed`, severity via `allowedSeverity`, default `warn`), `required` (module must depend on X).
  - Group matching: capture in `from.path` (`^src/([^/]+)/`), back-reference `$1` in `to.path`/`to.pathNot`. This is what makes "same package = free, other package = entry points only" expressible in one rule.
  - `circular: true`, with `via` / `viaOnly` filters; `viaOnly: { dependencyTypesNot: ["type-only"] }` bans only cycles that exist at runtime.
  - `dependencyTypes` (`type-only`, `npm-dev`, `core`, ...), `reachable` (dead code / transitive deps), `orphan`, `moreUnstable` (Stable Dependencies Principle).
- **Ratchet.** `--baseline` writes known violations; `--baseline-mode shrink-only` only lets the file shrink; reporters flag stale entries ([options reference, `baseline`](https://github.com/sverweij/dependency-cruiser/blob/main/doc/options-reference.md#baseline)).

#### The reference deep-module config

[`mattpocock/skills` setup-ts-deep-modules/dependency-cruiser.config.cjs](https://github.com/mattpocock/skills/blob/main/skills/in-progress/setup-ts-deep-modules/dependency-cruiser.config.cjs) (with its [SKILL.md](https://github.com/mattpocock/skills/blob/main/skills/in-progress/setup-ts-deep-modules/SKILL.md)). Shape: `PACKAGES_ROOT/<pkg>/` where **root files are the public entry points** (several small ones preferred over a barrel) and **any subfolder is private** (`lib/` implementation, `tests/` tests). Five `error` rules:

1. `entrypoint-boundary-from-app`: non-package code may not import `^R/[^/]+/[^/]+/` (package internals).
2. `entrypoint-boundary-across-packages`: package `$1` may not import internals of any package except `^R/$1/`.
3. `tests-through-entrypoints`: `<pkg>/tests/` may import entry points and its own fixtures, never internals (not even its own package's).
4. `tests-folder-is-private`: only tests may import `tests/`.
5. `no-circular`: runtime cycles banned (`viaOnly` excluding `type-only`).

Layering is left as a commented stub. Options: `tsPreCompilationDeps: true` (needed for `type-only` detection), `tsConfig`, `doNotFollow: node_modules`. The rules are purely path-depth based, so they work unchanged for any `PACKAGES_ROOT`.

Note the reference assumes a flat `src/packages/<pkg>` folder inside one app. If the monorepo instead makes each TS unit a bun workspace package, cross-package imports go through the package name. dependency-cruiser resolves workspace symlinks to real paths by default (`preserveSymlinks: false`), so path rules still apply, but this should be smoke-tested once the shape is fixed.

### Modern / alternative options

- **package.json `exports`** on workspace packages: deep imports into a package that does not export the path fail to resolve under TypeScript `moduleResolution: "bundler"`/`"nodenext"`. Zero-tool, compile-time, but only covers the package surface: no layers, no cycles, no context independence. A good complement, not a replacement.
- **Biome 2.x** ([noPrivateImports](https://biomejs.dev/linter/rules/no-private-imports/), [noImportCycles](https://biomejs.dev/linter/rules/no-import-cycles/)), both since v2.0.0, both in the `project` domain (activates the Biome scanner).
  - `noPrivateImports` (recommended, warn): JSDoc `@private` / `@package` tags on exports; `@package` = visible to the same folder and subfolders. It is per-symbol and opt-in by annotation, not path policy; it cannot say "context A never imports context B".
  - `noImportCycles` (not recommended by default, warn, "computationally expensive"): `ignoreTypes` default on.
  - Verdict: good editor-time feedback if Biome is the linter (decided elsewhere), but no layers / independence rules, so it can't replace dependency-cruiser.
- **eslint-plugin-boundaries** (JS Boundaries, v7.4.5, active, ~1k stars) ([docs](https://www.jsboundaries.dev/docs/overview/)): element types from folder descriptors plus allow/disallow policies; the docs say it works with Oxlint. But Oxlint JS plugins are still **alpha** and eslint-plugin-boundaries is not on Oxlint's conformance-tested list ([Oxlint JS plugins](https://oxc.rs/docs/guide/usage/linter/js-plugins.html)). Pulling ESLint in only for this goes against "modern tooling first".
- **Sheriff** (`sheriff-arch/sheriff`, ESLint-based, ~330 stars) and **Nx `enforce-module-boundaries`** (needs Nx) were not pursued: both bring a framework (ESLint / Nx) this repo otherwise doesn't need.

## Python

### import-linter (recommended)

- **Status.** v2.18 released **2026-12-17**; 17 minor releases since 2025-10; repo pushed today; BSD-2; Python >=3.11 incl. 3.14/3.15 and free-threaded ([release notes](https://github.com/seddonym/import-linter/blob/main/docs/release_notes.md), [pyproject](https://github.com/seddonym/import-linter/blob/main/pyproject.toml)). Moved to an `import-linter` GitHub organisation in 2.17. The graph is built by [grimp](https://github.com/seddonym/grimp), which has a Rust core (~30% of its code), with a file cache between runs ([caching](https://github.com/seddonym/import-linter/blob/main/docs/caching.md)).
- **Contract types** ([docs/contract_types](https://github.com/seddonym/import-linter/tree/main/docs/contract_types)):
  - `layers`: ordered list, multi-item layers (`|` independent siblings, `:` non-independent), `containers` (apply the same layering inside each context), `exhaustive` (every child must be in a layer).
  - `independence`: listed modules may not import each other, directly or indirectly.
  - `forbidden`: source modules may not import forbidden modules (incl. external packages with `include_external_packages`); 2.18 adds `allowed_imports`.
  - `protected` (newer): only an allow-list of importers may import the protected modules; wildcards (`foo.**.models`); works on external packages too (e.g. "only `infra` may import `boto3`").
  - `private_modules` (**added 2.17**): modules with a leading underscore are scoped to their parent package; nothing outside may import them or their descendants. **Direct imports only**: going through a public sibling that re-exports is allowed, which is exactly the deep-module semantics.
  - `acyclic_siblings` (**added 2.6**): no cycles between siblings, drilling down `depth` generations (default 10); output says which edges to remove.
  - Shared options: `ignored_imports` (renamed from `ignore_imports` in 2.18), `unmatched_ignored_imports_alerting` (fails on stale ignores: the ratchet), `broken_contract_guidance` (text telling the agent how to fix a break).
- **Config.** `[tool.importlinter]` in `pyproject.toml`, `.importlinter`, or (since 2.18) `importlinter.toml`. `root_packages = [...]` takes several packages; `exclude_type_checking_imports = true` mirrors TS's type-only exclusion ([configure](https://github.com/seddonym/import-linter/blob/main/docs/get_started/configure.md)).
- **uv workspaces.** No explicit workspace support: the root packages must be **importable** in the environment that runs `lint-imports`. With a uv workspace, `uv sync --all-packages` installs every member editable into the root venv, so one root-level config listing each member's import package works. (Inference from the importability requirement; not stated in the docs.)
- **prek / CI.** Ships `.pre-commit-hooks.yaml` (id `import-linter`, `language: system`, `pass_filenames: false`), so it runs from the uv venv: `uv run lint-imports`.

### Tach (runner-up)

- **Model** ([configuration docs](https://github.com/tach-org/tach/blob/main/docs/usage/configuration.md)): `tach.toml` with `[[modules]]` (`path`, `depends_on`, `cannot_depend_on`, `layer`, `visibility`, `utility`), `[[interfaces]]` (`expose` regexes = the public surface, optional `visibility`, `exclusive`), top-level `layers`, `forbid_circular_dependencies`, `exact` (fail on unused declared deps), `source_roots` (one per monorepo package, e.g. `["contexts/claims/src", ...]`). Rust core; scans source directly (no need to be importable).
- **Strengths.** `expose` is the most direct "deep-module surface" model of any Python tool: the public interface is declared, not inferred from underscores. `depends_on` is an allowlist (stricter default than import-linter's blocklists).
- **Maintenance risk.** Gauge (the VC-backed company behind it) marked it **UNMAINTAINED** in 2025; after about a year the original author transferred the repo and PyPI name to a new `tach-org` org with a single community maintainer (the basedpyright author) ([tach-org/tach#791](https://github.com/tach-org/tach/issues/791)). Releases resumed: v0.35.3 on 2026-10-06; last push 2026-10-29. `tach show`/`upload` depended on the defunct `app.gauge.sh` ([#850](https://github.com/tach-org/tach/issues/850)). Healthy again, but a bus factor of one after an abandonment.

### Others considered

- **ruff**: no architecture contracts (import-linter-in-ruff is an open request, [astral-sh/ruff#1912](https://github.com/astral-sh/ruff/issues/1912)). `TID251` banned-api is useful for one-off bans; `PLC2701 import-private-name` flags importing `_names` from another module but is **preview-only** ([docs](https://docs.astral.sh/ruff/rules/import-private-name/)). Neither does layers or independence.
- **ArchUnitPython / PyTestArch** (test-API style), **Polylith** (a whole monorepo methodology), **Deply**, and commercial "code-governance": not primary-source-verified beyond their READMEs, and none beats import-linter on maturity for this need.

## Sketch: equivalent rule set

The shape is still open (sibling tickets on #20), so this assumes a generic layout: each bounded context (`claims_handling`, `portfolio_analytics`) holds deep modules; each module's public surface is its root files; implementation lives in a private subfolder; one `shared_kernel` is importable by everyone.

### TypeScript (dependency-cruiser)

Take the reference config as-is (rules 1-5) with `PACKAGES_ROOT` pointed at where TS deep modules live, then add:

```js
// contexts may not import each other (only via generated contracts, see #20 "cross-context contracts")
{
  name: "context-independence",
  severity: "error",
  from: { path: "^contexts/([^/]+)/" },
  to:   { path: "^contexts/[^/]+/", pathNot: ["^contexts/$1/", "^contexts/shared_kernel/"] },
},
// layering inside a context: domain imports nothing from application/infrastructure/ui
{
  name: "domain-is-innermost",
  severity: "error",
  from: { path: "^contexts/[^/]+/[^/]+/domain/" },
  to:   { path: "/(application|infrastructure|ui)/" },
},
{
  name: "application-not-infrastructure",
  severity: "error",
  from: { path: "/application/" },
  to:   { path: "/(infrastructure|ui)/" },
},
// keep npm SDKs out of the domain core
{
  name: "domain-no-aws-sdk",
  severity: "error",
  from: { path: "/domain/" },
  to:   { dependencyTypes: ["npm"], path: "@aws-sdk" },
},
```

Run `depcruise --config .dependency-cruiser.cjs <roots>` in prek and CI. Use `--baseline --baseline-mode shrink-only` only if violations are ever introduced deliberately.

### Python (import-linter, `importlinter.toml` at repo root)

Convention: implementation goes in `_internal/` (or `_lib/`), so `private_modules` gives the same "root is public, subfolder is private" rule as the TS config.

```toml
root_packages = ["claims_handling", "portfolio_analytics", "shared_kernel"]
exclude_type_checking_imports = true

[[contracts]]
name = "Deep modules: _private internals stay inside their package"
type = "private_modules"
broken_contract_guidance = "Import the module's public entry point, not its _internal package."

[[contracts]]
name = "Bounded contexts are independent"
type = "independence"
modules = ["claims_handling", "portfolio_analytics"]

[[contracts]]
name = "Layers inside each context"
type = "layers"
containers = ["claims_handling", "portfolio_analytics"]
layers = ["entrypoints", "infrastructure", "application", "domain"]
exhaustive = true

[[contracts]]
name = "No cycles between sibling modules"
type = "acyclic_siblings"
ancestors = ["claims_handling", "portfolio_analytics", "shared_kernel"]

[[contracts]]
name = "Only infrastructure talks to AWS"
type = "protected"
protected_modules = ["boto3", "botocore"]
allowed_importers = ["claims_handling.infrastructure", "portfolio_analytics.infrastructure"]
# needs include_external_packages = true at the top level
```

Run `uv run lint-imports` in prek and CI after `uv sync --all-packages`.

### Rule parity

| Rule | TS | Python |
|---|---|---|
| Entry points only | reference rules 1-2 | `private_modules` |
| Tests through entry points | reference rules 3-4 | not covered by import-linter if `tests/` sits outside the root packages (see open questions) |
| Context independence | `context-independence` | `independence` |
| Layers | `domain-is-innermost`, ... | `layers` + `containers` + `exhaustive` |
| No cycles | `no-circular` (runtime only) | `acyclic_siblings` (+ `exclude_type_checking_imports`) |
| SDK confinement | `domain-no-aws-sdk` | `protected` on `boto3` |

## Open questions

- **Python tests through the public surface.** import-linter only checks modules inside `root_packages`. If tests live in a top-level `tests/` dir (the usual uv layout) they aren't checked. Options: include a `tests` package as a root and add a `forbidden`/`private_modules` rule, or use ruff `PLC2701` (preview). Decide with the test-layout ticket.
- **Underscore convention vs declared interface.** import-linter's surface is "anything not underscored". Tach's `expose` is an explicit allowlist. If the explicit model is wanted, that is the main argument for Tach.
- **TS package shape.** The reference config assumes folders under one app. Whether TS deep modules are folders or bun workspace packages (with `exports`) is decided by the repo-shape ticket. The rules survive both, but symlink resolution should be smoke-tested.

## Sources

- dependency-cruiser: [releases](https://github.com/sverweij/dependency-cruiser/releases), [rules reference](https://github.com/sverweij/dependency-cruiser/blob/main/doc/rules-reference.md), [options reference](https://github.com/sverweij/dependency-cruiser/blob/main/doc/options-reference.md)
- Reference config: [mattpocock/skills setup-ts-deep-modules](https://github.com/mattpocock/skills/tree/main/skills/in-progress/setup-ts-deep-modules)
- Biome: [noPrivateImports](https://biomejs.dev/linter/rules/no-private-imports/), [noImportCycles](https://biomejs.dev/linter/rules/no-import-cycles/)
- Oxlint: [JS plugins](https://oxc.rs/docs/guide/usage/linter/js-plugins.html); eslint-plugin-boundaries: [docs](https://www.jsboundaries.dev/docs/overview/)
- import-linter: [release notes](https://github.com/seddonym/import-linter/blob/main/docs/release_notes.md), [contract types](https://github.com/seddonym/import-linter/tree/main/docs/contract_types), [caching](https://github.com/seddonym/import-linter/blob/main/docs/caching.md), [pre-commit hook](https://github.com/seddonym/import-linter/blob/main/.pre-commit-hooks.yaml)
- Tach: [repo](https://github.com/tach-org/tach), [configuration](https://github.com/tach-org/tach/blob/main/docs/usage/configuration.md), [maintenance thread #791](https://github.com/tach-org/tach/issues/791)
- ruff: [PLC2701](https://docs.astral.sh/ruff/rules/import-private-name/), [import-linter request #1912](https://github.com/astral-sh/ruff/issues/1912)
