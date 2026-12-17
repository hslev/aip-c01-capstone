# Modern lint, format and type-check tooling for Python and TypeScript (2026)

Research for [#25](https://github.com/hslev/aws-learning-journey/issues/25), child of map [#20](https://github.com/hslev/aws-learning-journey/issues/20). Snapshot taken 2026-12-17. Versions come from PyPI/npm registry metadata and GitHub Releases on that date.

## TL;DR: recommended pick per slot

| Slot | Pick | Runner-up / fallback | Why |
|---|---|---|---|
| Python lint | **ruff** 0.17.8 | none needed | Production/Stable on PyPI, the de facto standard, ships an official hook |
| Python format | **ruff format** | none | Same binary, Black-compatible |
| Python type check | **ty** 1.5.0 (`all = "error"`) | pyrefly 1.5.3 | Reached 1.0 stable on 2026-12-01. Same vendor as uv/ruff. Built-in Pydantic v2 support. Official hook |
| TS lint | **oxlint** 1.98 + type-aware (`--type-aware`) | Biome 2.6 lint | Covers 60 of 62 typescript-eslint type-aware rules using the real TS 7 checker |
| TS format | **oxfmt** 0.83 | Biome format | ~99% Prettier conformance, built-in Tailwind class sorting and import sorting |
| TS type check | **tsc from `typescript@7`** (native Go port) | none | TS 7.0 stable since Jul 2026 and now `latest` on npm, about 10x faster |

Alternative TS pick: **Biome 2.6** handles both lint and format in one tool and one config. It loses on type-aware rules (Biome uses its own inference engine, not tsc) and on Tailwind sorting (`useTailwindSortedClasses` is still nursery). Choose it if "one binary, one config" matters more than full type-aware coverage.

## Python

### Lint and format: ruff

- Latest is 0.17.8, released 2026-12-17. PyPI classifier: `Development Status :: 5 - Production/Stable` ([PyPI](https://pypi.org/project/ruff/), [releases](https://github.com/astral-sh/ruff/releases)).
- The 0.17.8 notes are mostly preview changes: rule categories were reorganised (224 rules moved, the `security` category was removed) and some new defaults were added. Pin the minor version, because ruff stays 0.x and minor bumps can change rules ([releases](https://github.com/astral-sh/ruff/releases)).
- Official hook: [astral-sh/ruff-pre-commit](https://github.com/astral-sh/ruff-pre-commit) (active, pushed 2026-12-17).
- Suggested rule sets for this repo's goals (DDD, async-first, pydantic/dataclasses): `E, W, F, I, B, UP, SIM, RUF, ASYNC, S, PT, N, C4, PL, TID` (use `TID251/TID252` for banned imports, which also enforces the "no aioboto3/aiobotocore" preference), `ARG`, `PTH`, `TC`, `ERA`, `FBT`, `DTZ`. This list is my recommendation, not vendor guidance. Start from `select = ["ALL"]` with targeted ignores only if the team wants maximum strictness.

### Type check: options compared

| Tool | Version (date) | Status | Notes |
|---|---|---|---|
| **ty** (Astral, Rust) | 1.5.0 (2026-12-17) | 1.0.0 shipped 2026-12-01 as "the first stable release". PyPI: Production/Stable | Claims 10-100x faster than mypy/pyright. LSP included (VS Code, PyCharm, Neovim). Built-in Pydantic, attrs, Django, pytest support. Minor releases may add new errors, so pin the minor version. [releases](https://github.com/astral-sh/ty/releases), [docs](https://docs.astral.sh/ty/) |
| **pyrefly** (Meta, Rust) | 1.5.3 (2026-12-08) | Production/Stable | Pydantic `model_validate`/`model_construct` checking added in 1.5.0. Reads mypy/pyright config for migration. [releases](https://github.com/facebook/pyrefly/releases), [docs](https://pyrefly.org/en/docs/) |
| basedpyright | 1.40.2 (2026-10-04) | No status classifier, active repo | Strict pyright fork with Pylance features. Node-based and slower. A mature fallback. [repo](https://github.com/DetachHead/basedpyright) |
| zuban | 0.11.2 (2026-12-07) | PyPI: `1 - Planning` | Too early. [repo](https://github.com/zubanls/zuban) |
| mypy | 2.5.0 (2026-12-16) | Stable | Legacy baseline and slow. Not first choice under the modern-tooling preference |
| pyright | 1.1.414 (2026-09-10) | Stable | Superseded by basedpyright/ty for this use |

**Why ty over pyrefly:** both are stable and fast. ty wins on this stack because:
1. It comes from the same vendor as uv and ruff (`uvx ty check`, `[tool.ty]` in `pyproject.toml`).
2. It documents Pydantic v2 support in detail: required fields, defaults, `Field`/`Annotated` aliases, strict vs lax mode, `extra`, `frozen`, generic/nested models, `RootModel`, `pydantic_settings.BaseSettings`, and Pydantic dataclasses ([ty pydantic docs](https://docs.astral.sh/ty/features/third-party/pydantic/)).
3. It has an official hook ([astral-sh/ty-pre-commit](https://github.com/astral-sh/ty-pre-commit)).

ty's documented Pydantic limitations: it does no runtime validation and no `Field(gt=0)` constraint checks, alias handling is incomplete (`AliasChoices`/`AliasPath`), dict contents for `model_validate` are checked only shallowly, and custom validator input types are not modelled.

**Strictness:** ty rule levels are `error`/`warn`/`ignore`. Set `all = "error"` under `[tool.ty.rules]` (or pass `--error all`) to get strict mode ([ty rules](https://docs.astral.sh/ty/rules/)).

## TypeScript

### Type check: TypeScript 7 (native)

- TypeScript 7.0 (the Go port, "Project Corsa") was announced stable on about 2026-07-08 ([announcement](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)). It ships under the `typescript` package with the `tsc` entry point. npm `latest` is `7.0.2`, with `7.1.1-rc` and a 7.2 nightly also published ([npm](https://www.npmjs.com/package/typescript)).
- Speedups are typically 8-12x on full builds. `strict` is on by default, and options deprecated in 6.0 (for example `baseUrl`) are now hard errors.
- `microsoft/typescript-go` was archived on 2026-09-01. Development continues in `microsoft/TypeScript`. The `@typescript/native-preview`/`tsgo` package is obsolete, so use `typescript@7`.

### Lint: options compared

| Tool | Version | Type-aware | Tailwind / React | Notes |
|---|---|---|---|---|
| **oxlint** | 1.98.0 (2026-12-14) | Yes. `--type-aware` covers 60 of 62 typescript-eslint type-aware rules through `tsgolint` (TS 7.0 Go) or the newer `tsrs` (Rust port of TS 7.1). Optional `--type-check` reports TS errors, but only for linted files | React and hooks rules are built in | The docs still describe type-aware mode as having incomplete coverage and high memory use on very large repos. 1.x minor releases still carry "BREAKING CHANGES" sections. [type-aware docs](https://oxc.rs/docs/guide/usage/linter/type-aware.html), [releases](https://github.com/oxc-project/oxc/releases) |
| **Biome lint** | 2.6.11 (2026-12-12) | Partial, through Biome's own inference engine (rewritten on salsa in 2.6), not tsc. Rules include `noFloatingPromises`, `noMisusedPromises`, `noUnsafeMemberAccess` (nursery) | React domain auto-enables from `react` dependency. Tailwind domain rules (`useTailwindSortedClasses`, `noTailwindConflictingClasses`) are all **nursery** | 500+ rules. JS plugins are a developer preview. [v2.6 blog](https://biomejs.dev/blog/biome-v2-6/), [domains](https://biomejs.dev/linter/domains/) |
| ESLint + typescript-eslint | 10.17.0 / 8.76.0 | Yes (full, via TS program) | Mature plugins | Flat config only in v10. Legacy-generation speed. Use only if a plugin is missing elsewhere |

### Format: options compared

| Tool | Version | Prettier parity | Tailwind sort | Notes |
|---|---|---|---|---|
| **oxfmt** | 0.83.0 (2026-12-14) | About 99% of conformance suite | Built in (`sortTailwindcss`) | Import sorting built in. Handles JS/TS/JSON/CSS/SCSS/YAML/Markdown/HTML. Still 0.x, with no stability label in the docs ([formatter docs](https://oxc.rs/docs/guide/usage/formatter.html)) |
| Biome format | 2.6.11 | High for JS/TS. Markdown about 92%, YAML 100% | Only through a nursery lint rule | Mature formatter |
| Prettier + prettier-plugin-tailwindcss | 3.10.3 / 0.8.1 | Reference | Yes | Legacy-generation speed |

### shadcn/ui, React, Tailwind, bun compatibility

- The shadcn changelog (latest entry Oct 2026) does not mention any linter or formatter ([changelog](https://ui.shadcn.com/docs/changelog)), so the tooling choice does not affect shadcn.
- Tailwind v4 class sorting is the deciding factor: oxfmt does it inside the formatter (stable path), while Biome does it in a nursery lint rule.
- bun: all the picks are plain npm packages or native binaries and run with `bunx oxlint` / `bunx oxfmt` / `bunx tsc`. No bun-specific integration is needed.

## prek hooks and CI

- prek is a Rust drop-in replacement for pre-commit. It reads `.pre-commit-config.yaml` or native `prek.toml`, supports workspace/monorepo mode with per-project configs, has a `repo: builtin` set of offline hooks, and uses uv for Python environments. Latest is v0.6.1 (2026-12-07) ([docs](https://prek.j178.dev/), [repo](https://github.com/j178/prek)).
- Official hook repos: `astral-sh/ruff-pre-commit`, `astral-sh/ty-pre-commit`, `biomejs/pre-commit`. I found no dedicated official oxc hook repo, so wire oxlint/oxfmt/tsc as `repo: local` hooks with `language: system` (running the workspace's bun-installed binaries). That also keeps versions in one place, `package.json`.
- CI speed: every pick except tsc is a Rust native binary, and tsc 7 is native Go. Lint, format and type check across both languages should take seconds, not minutes. Run the same prek config in GitHub Actions (`prek run --all-files`) so CI and local stay identical.

## Open points / risks

- oxfmt is 0.x and oxlint 1.x minors can break: pin exact versions and upgrade deliberately.
- ty minor releases can add new diagnostics by policy: pin `ty~=1.5.0` and bump on purpose.
- TS 7 hard-errors on 6.0-deprecated tsconfig options. Templates generated by shadcn/Vite may need `baseUrl` removed and `paths` kept.
- Type-aware oxlint in a monorepo may need dependent packages' `.d.ts` built first.
