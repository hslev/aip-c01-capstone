# Dependency-boundary enforcement for TypeScript and Python

Research for [#22](https://github.com/hslev/aws-learning-journey/issues/22), child of map [#20](https://github.com/hslev/aws-learning-journey/issues/20). Checked 2026-12-17.

**Question.** Which tools enforce deep modules and a clean dependency graph in this monorepo (Python/uv + TypeScript/bun), and what do their rules look like?

## TL;DR

- **TypeScript: dependency-cruiser** stays the pick. It is the only tool that expresses the whole reference rule set (entry-point boundary with `$1` back-references, tests-through-entry-points, cycle ban that ignores type-only edges, layering) in one config, and it is very actively maintained (v18.9.1, 2026-12-08; TS 7.1 native-compiler support since v18.8.0; big cycle-detection speed-ups in 18.8/18.9.1).
  - **Biome 2** (`noPrivateImports`, `noImportCycles`) is the modern, in-linter complement: cheap cycle and visibility checks in the editor, but folder/JSDoc-based, not a substitute for path rules.
  - **package.json `exports`** on each bun workspace package gives a compile-time boundary *between* workspace packages for free.
  - eslint-plugin-boundaries (works under Oxlint JS plugins, which are still alpha) and Sheriff are viable but add an ESLint-shaped dependency for no extra expressiveness.
- **Python: import-linter** is the pick. It now covers every rule we need natively: `layers`, `independence`, `forbidden`, `protected`, **`private_modules`** (new in 2.17, 2026-11-18: the deep-module surface rule) and **`acyclic_siblings`** (2.6). Very active (2.18 released 2026-12-17), Rust-backed graph builder (grimp), file cache, ships a pre-commit hook, Python 3.11–3.15.
  - **Tach** (Rust, `tach.toml`) can express the same things and adds per-module `depends_on` allowlists and `interfaces.expose`, but it was abandoned by Gauge in 2025 and is now community-maintained by one person in `tach-org` (last release v0.35.3, 2026-10-06). Good tool, weaker bus factor.
  - Ruff has no boundary engine (request open since [ruff#1912](https://github.com/astral-sh/ruff/issues/1912)); `PLC2701 import-private-name` is preview-only and name-level. Use Ruff `banned-api` only for one-off API bans.
- **Recommendation:** dependency-cruiser (TS) + import-linter (Python), with the *same* deep-module convention in both languages: **the package root is public, anything under a private sub-folder is hidden** (TS: any subfolder; Python: an `_internal/` subpackage, i.e. leading underscore). Add Biome `noImportCycles` for editor feedback. Both checkers run from prek and CI as single repo-wide commands.

## TypeScript

### dependency-cruiser (reference config)

The reference config ([mattpocock/skills `setup-ts-deep-modules`](https://github.com/mattpocock/skills/blob/main/skills/in-progress/setup-ts-deep-modules/dependency-cruiser.config.cjs), still under `in-progress/`) treats each folder under `PACKAGES_ROOT` as a deep module whose **root files are the entry points** and whose **subfolders are private**. Five `forbidden` rules, all `error`:

| Rule | Effect |
| --- | --- |
| `entrypoint-boundary-from-app` | Code outside `PACKAGES_ROOT` may not import `^${R}/[^/]+/[^/]+/` (package internals). |
| `entrypoint-boundary-across-packages` | Package `$1` may import its own internals but not another package's (`pathNot: ^${R}/$1/`). |
| `tests-through-entrypoints` | `<pkg>/tests/` may import entry points and its own fixtures only, never internals (not even its own). |
| `tests-folder-is-private` | Only tests may import from any `tests/`. |
| `no-circular` | `circular: true` with `viaOnly: { dependencyTypesNot: ["type-only"] }`, so only runtime cycles fail. |

Layering is left as a commented stub. Options: `tsPreCompilationDeps: true` (needed so `type-only` edges are visible), `tsConfig`, `doNotFollow: node_modules`.

Capabilities confirmed in the [rules reference](https://github.com/sverweij/dependency-cruiser/blob/main/doc/rules-reference.md):

- `forbidden` / `allowed` (+ `allowedSeverity`, default `warn`) / `required` rule sets.
- Group matching: capture in `from.path`, reuse as `$1` in `to.path`/`to.pathNot`. This is what makes "same package = free, other package = entry points only" a single rule.
- `circular` with `via` / `viaOnly`; `dependencyTypes(Not)` including `type-only`.
- `reachable` (dead code, transitive deps), `orphan`, `moreUnstable` (stable-dependencies principle).
- Ratchet for adoption: `--baseline` / `--ignore-known` (per mattpocock/skills [PR #1441](https://github.com/mattpocock/skills/pull/1441), which checked these against current docs).

Maintenance ([releases](https://github.com/sverweij/dependency-cruiser/releases)): v18.9.1 on 2026-12-08; v18.8.0 added TypeScript 7.1 (native compiler) support and "seriously faster" cycle detection; v18.9.0 Babel 8 and lower memory; v18.9.1 limits cycle detection to strongly connected components with O(V+E) traversals. Repo not archived, pushed 2026-12-15.

Not verified: bun is not mentioned in the release notes. dependency-cruiser is a Node CLI; running it via `bunx depcruise` should work but must be proven in the first build slice.

### Modern / alternative options

| Tool | What it enforces | Verdict |
| --- | --- | --- |
| **Biome 2** [`noPrivateImports`](https://biomejs.dev/linter/rules/no-private-imports/) | JSDoc visibility: `@private` (module-only), `@package` (same folder and subfolders). Recommended, on by default since v2.0.0; activates the project scanner. | Complement. Symbol-level, folder-based; can't express "only root files are public" or layering. |
| **Biome 2** [`noImportCycles`](https://biomejs.dev/linter/rules/no-import-cycles/) | Import cycles; `ignoreTypes` (default on) skips `import type`. Since v2.0.0, not recommended (must enable), described as expensive. | Complement: editor-time cycle feedback. dependency-cruiser remains the CI gate. |
| **package.json `exports`** per bun workspace package | Deep imports into another workspace package (`@x/pkg/lib/foo`) don't resolve under `moduleResolution: bundler`/`nodenext`. | Use it. Free compile-time boundary between packages; doesn't cover folders inside one app. |
| **eslint-plugin-boundaries** ([jsboundaries.dev](https://www.jsboundaries.dev/docs/overview/)) v7.4.x | Element types from folder descriptors, dependency policies, entry-point / private rules. Docs say it works with Oxlint. | Viable, but Oxlint [JS plugins are alpha](https://oxc.rs/docs/guide/usage/linter/js-plugins.html) and it isn't on Oxlint's conformance-tested list. Same expressiveness, more moving parts. |
| **Sheriff** (`sheriff-arch/sheriff`) | Barrel-file module boundaries + tag-based dependency rules, ESLint-based. | Smaller project (~330 stars); enforces one `index.ts` barrel, which the reference config deliberately avoids. |
| Nx `enforce-module-boundaries` | Tag-based project deps. | Requires adopting Nx; out of scope given mise + bun workspaces. |

## Python

### Candidates

| | **import-linter** | **Tach** | **Ruff** |
| --- | --- | --- | --- |
| Layers | `layers` (ordered, `containers`, `exhaustive`, multi-item/independent layers) | top-level `layers`, `layers_explicit_depends_on` | no |
| Context independence | `independence` | per-module `depends_on` / `cannot_depend_on` | no |
| Public-API-only (deep-module surface) | **`private_modules`** (2.17): `_`-prefixed modules scoped to their parent package; `protected` (allow-list of importers, wildcards) | `[[interfaces]] expose = [...]` regexes, `visibility`, `exclusive` | `PLC2701` (preview, name-level only) |
| Cycle ban | **`acyclic_siblings`** (2.6): drills down generations, reports minimal edges to remove | `forbid_circular_dependencies = true` | no |
| External deps | `include_external_packages` + `forbidden`/`protected` (e.g. "only `foo.adapters` imports boto3") | `tach check-external` | `banned-api` |
| Engine / speed | grimp (Python + Rust core), file cache `.import_linter_cache` | Rust, own cache | Rust |
| Monorepo / uv | `root_packages = [...]`; graph built from importable packages, so run via `uv run` after `uv sync --all-packages` so every workspace member is importable | `source_roots = ["pkgA/src", ...]`, scans source directly | n/a |
| prek / CI | ships `.pre-commit-hooks.yaml` (`lint-imports`, `pass_filenames: false`) | pre-commit hook documented | already in stack |
| Config | `pyproject.toml`, `.importlinter`, or (2.18) `importlinter.toml` | `tach.toml` (+ per-folder domain files) | `pyproject.toml` |
| Maintenance | Very active: 2.18 on 2026-12-17, 2.17 on 2026-11-18, moved to an `import-linter` GitHub org; BSD-2 | Gauge abandoned it in 2025; transferred to `tach-org` with one community maintainer (DetachHead, basedpyright author); v0.35.3 on 2026-10-06 | Astral |

Sources: import-linter [release notes](https://github.com/seddonym/import-linter/blob/main/docs/release_notes.md), [contract types](https://github.com/seddonym/import-linter/tree/main/docs/contract_types), [caching](https://github.com/seddonym/import-linter/blob/main/docs/caching.md), [pyproject](https://github.com/seddonym/import-linter/blob/main/pyproject.toml); Tach [README](https://github.com/tach-org/tach), [configuration](https://github.com/tach-org/tach/blob/main/docs/usage/configuration.md), [handover thread tach#791](https://github.com/tach-org/tach/issues/791); Ruff [PLC2701](https://docs.astral.sh/ruff/rules/import-private-name/).

Notable import-linter details:

- `private_modules` checks **direct** imports only; an outside module importing `pkg.public` which imports `pkg._internal` is fine (that is the point of a deep module).
- `ignored_imports` + `unmatched_ignored_imports_alerting` acts as an adoption ratchet (no baseline file). `broken_contract_guidance` (2.14) lets each contract print *how to fix it*: useful for agents.
- `exclude_type_checking_imports = true` is the Python analogue of dependency-cruiser's `type-only` exclusion.
- 2.18 tightened overlapping-package handling in `forbidden` contracts (may break existing contracts; irrelevant for a fresh repo).

Other options seen but not recommended: ArchUnitPython / PyTestArch (test-API style), Deply, Polylith (a repo-structure methodology, complementary), code-governance (commercial; marketing claims only). None beat import-linter on maturity or rule coverage.

### Why import-linter over Tach

Both express the needed rules. The "modern tooling first" preference points at Tach (Rust, interfaces as first-class config), but: import-linter now matches Tach's last unique advantages (`private_modules` for public surface, `acyclic_siblings` for cycles), its graph core is already Rust, and its maintenance record is unbroken while Tach's continuity rests on one volunteer after a vendor abandonment. Tach's `depends_on` allowlist per module is nicer for a modular monolith; revisit if import-linter's `layers` + `independence` becomes awkward.

## Equivalent rule sets (sketch)

Shared convention, both languages: a module's **root is its interface**; implementation lives in a private subfolder; tests go through the interface; no runtime cycles; contexts are independent; within a context, layers point inward (domain at the bottom).

### TypeScript (`.dependency-cruiser.cjs`, extends the reference)

```js
const R = "apps/web/src/packages"; // per app; set by the structure ticket
module.exports = {
  forbidden: [
    // ...the five reference rules unchanged (entry points, tests, no-circular)...
    {
      name: "contexts-independent",
      comment: "Claims Handling and Portfolio Analytics never import each other; share via contracts.",
      severity: "error",
      from: { path: `^${R}/(claims|portfolio)/` },
      to: { path: `^${R}/(claims|portfolio)/`, pathNot: `^${R}/$1/` },
    },
    {
      name: "domain-is-innermost",
      severity: "error",
      from: { path: `^${R}/[^/]+/domain/` },
      to: { path: `^${R}/[^/]+/(application|adapters|ui)/` },
    },
  ],
  options: { tsPreCompilationDeps: true, tsConfig: { fileName: "tsconfig.json" },
             doNotFollow: { path: "node_modules" } },
};
```

Plus: each bun workspace package declares `"exports"` (entry points only), and `biome.json` enables `noImportCycles` (warn) for editor feedback.

### Python (`importlinter.toml` at repo root, run with `uv run lint-imports`)

```toml
root_packages = ["claims_handling", "portfolio_analytics", "shared_kernel"]
include_external_packages = true
exclude_type_checking_imports = true

[[contracts]]
name = "Deep modules: _internal is private to its package"
type = "private_modules"   # pkg/__init__.py (+ root files) public; pkg/_internal/** hidden

[[contracts]]
name = "Bounded contexts are independent"
type = "independence"
modules = ["claims_handling", "portfolio_analytics"]

[[contracts]]
name = "Layers point inward"
type = "layers"
containers = ["claims_handling", "portfolio_analytics"]
layers = ["entrypoints", "adapters", "application", "domain"]
exhaustive = true

[[contracts]]
name = "No cycles at any depth"
type = "acyclic_siblings"
ancestors = ["claims_handling", "portfolio_analytics", "shared_kernel"]

[[contracts]]
name = "Only adapters touch AWS"
type = "protected"
protected_modules = ["boto3", "botocore"]
allowed_importers = ["*.adapters"]
broken_contract_guidance = "Go through a port in application/; boto3 lives in adapters/."

[[contracts]]
name = "Domain is pure (no pydantic in the core)"
type = "forbidden"
source_modules = ["*.domain"]
forbidden_modules = ["pydantic", "boto3"]
```

Mapping to the TS rules: entry-point boundary -> `private_modules`; intra-package freedom -> built in (siblings and parent may import `_internal`); tests through entry points -> **not enforced**: tests in a top-level `tests/` are outside `root_packages`, so import-linter never analyses them (add `tests` as a root package or accept the gap); no-circular -> `acyclic_siblings`; layering / context independence -> `layers` / `independence`. The wildcard forms (`*.adapters`, `*.domain`) must be checked against import-linter's wildcard rules when wiring; the layer names depend on the structure ADR.

## Open questions surfaced

1. **Python package convention for the private surface.** import-linter keys privacy on a leading underscore (`_internal/`), while the TS reference keys it on "any subfolder". Do we adopt `_internal/` (or `_`-prefixed modules) as a repo-wide Python rule, or use `protected` contracts per package instead?
2. **Cross-context contracts.** `independence` forbids direct imports between contexts; the shared `ClaimSettled` schema (already in #20's "Not yet specified") must live in a third package (`shared_kernel` / contracts package) that both may import.
3. **dependency-cruiser under bun**: verify `bunx depcruise` with `tsPreCompilationDeps` in the first build slice.
