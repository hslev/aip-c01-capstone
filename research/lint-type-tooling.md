# Modern lint, format and type-check tooling for Python and TypeScript (2026)

Research for [#25](https://github.com/hslev/aws-learning-journey/issues/25), a child of map [#20](https://github.com/hslev/aws-learning-journey/issues/20).
Checked on 2026-12-17 against PyPI, the npm registry, GitHub releases and official docs. Versions come from the registries on that date.

## Recommendation

| Slot | Pick | Fallback | Why |
|---|---|---|---|
| Python lint | **Ruff** 0.17.x | none needed | The de facto standard, Production/Stable, and the same binary also formats |
| Python format | **Ruff formatter** (`ruff format`) | none needed | Same tool and config as the linter, Black-compatible |
| Python type check | **ty** 1.x (strict: `all = "error"`) | Pyrefly 1.5.x | Stable since 1.0.0 (2026-12-01), from Astral (uv/Ruff), built-in Pydantic v2 model support, LSP included |
| TS lint | **Oxlint** 1.x with type-aware linting (`oxlint-tsgolint` or `tsrs` backend) | Biome 2.6 | Type-aware linting stable since 2026-07; 59-60 of typescript-eslint's ~61 type-aware rules; React rules; 12-18x faster than typescript-eslint |
| TS format | **Oxfmt** (0.x, beta) | Biome formatter (stable) | 100% Prettier JS/TS conformance, built-in Tailwind class and import sorting, faster than Biome |
| TS type check | **`tsc` from TypeScript 7** (`typescript@7.0.x`, native Go compiler) | none needed | TS 7.0 is the stable `latest` on npm; 8-12x faster full builds; `strict` on by default |

Hook runner: **prek** (v0.6.1). Every pick has an official pre-commit hook repo that prek can consume, or can run as a `local` hook via `uv run` / `bunx`.

## Python

### Ruff (lint + format)
- **Version:** 0.17.8 (2026-12-17), PyPI classifier `Production/Stable`. [PyPI](https://pypi.org/project/ruff/), [releases](https://github.com/astral-sh/ruff/releases)
- Still 0.x, and minor releases change preview behaviour. 0.17.8 moved 224 rules between categories and changed which rules are on by default, all of it under *preview*. Pin the version and do not enable `preview` in CI without reason. [releases](https://github.com/astral-sh/ruff/releases)
- **Rule selection:** prefer an explicit `select` over `ALL`. The docs warn that `ALL` implicitly enables new rules whenever you upgrade. [Ruff linter docs](https://docs.astral.sh/ruff/linter/)
- **Suggested explicit `select`** for this repo's async-first, pydantic/dataclass style (proposed here, not taken from a source): `E, F, W, I, UP, B, A, C4, SIM, RUF, ASYNC, S, PT, PTH, RET, TRY, PERF, PL, N, ERA, T20, TID, TC, FBT, DTZ, ARG`. `ASYNC` catches blocking calls inside async code (relevant for plain boto3 calls inside async handlers). Turn on `flake8-tidy-imports` banned-api to enforce bans such as `aioboto3`/`aiobotocore`.
- **Hook:** [`astral-sh/ruff-pre-commit`](https://github.com/astral-sh/ruff-pre-commit), active, updated 2026-12-17.

### Type checkers compared

| Tool | Version / status | Pydantic | LSP | Notes |
|---|---|---|---|---|
| **ty** (Astral) | 1.5.0, 2026-12-17; 1.0.0 shipped 2026-12-01 as "the first stable release"; `Production/Stable` | Built-in v2 support: constructors, `Field`/`Annotated` aliases, strict/lax, `extra`, frozen, generics, `RootModel`, `BaseSettings`, pydantic dataclasses | Yes (VS Code, PyCharm, Neovim) | Patch releases are bug fixes only; **minor releases may add new type errors**, so pin. Claims 10-100x faster than mypy/Pyright |
| **Pyrefly** (Meta) | 1.5.3, 2026-12-08; `Production/Stable` | `model_validate`/`model_construct` checking, lax-mode coercion (1.5.0) | Yes | Reads existing mypy/Pyright config; strong runner-up |
| basedpyright | 1.40.2 (PyPI 2026-10-04), active repo | Via dataclass_transform only | Yes (Pylance features) | Mature, but Node-based and slower; the legacy-generation option |
| zuban | 0.11.2, PyPI classifier `Planning` | Not documented | Yes | **AGPL**; mypy-compatible mode; too early |
| mypy | 2.5.0 | Plugin | No first-party LSP | Legacy default; slow |
| pyright | 1.1.414 (2026-09) | dataclass_transform | Yes | Superseded by basedpyright/ty for this use |

Sources: [ty releases](https://github.com/astral-sh/ty/releases), [ty docs](https://docs.astral.sh/ty/), [ty Pydantic support](https://docs.astral.sh/ty/features/third-party/pydantic/), [ty rules / severity](https://docs.astral.sh/ty/rules/), [Pyrefly releases](https://github.com/facebook/pyrefly/releases), [Pyrefly docs](https://pyrefly.org/en/docs/), [zuban docs](https://docs.zubanls.com/), and PyPI JSON for each package.

**ty strictness:** each rule is `error`, `warn` or `ignore`. You can make everything an error with `[tool.ty.rules] all = "error"` (or `--error all`). Warnings already fail the run (exit 1) unless you pass `--exit-zero-on-warning`. [ty rules](https://docs.astral.sh/ty/rules/)

**ty limitations for Pydantic:** no runtime validation semantics (it accepts `Field(gt=0)` violations, and lax mode accepts `"thirty"` for `int`). Alias handling is partial (`AliasChoices`/`AliasPath`). `model_validate` dict contents get only a shallow check, and custom validator input types are not fully modelled. These limits are acceptable because Pydantic sits only at the boundaries and tests cover validation. [ty Pydantic](https://docs.astral.sh/ty/features/third-party/pydantic/)

**Dataclasses:** recent ty releases handle `dataclass_transform`, `kw_only`, and `__replace__` on 3.13+. [ty releases](https://github.com/astral-sh/ty/releases)

**uv integration:** `uvx ty check` / `uv run ty check`. Configure it in `[tool.ty]` in `pyproject.toml`. **Hook:** [`astral-sh/ty-pre-commit`](https://github.com/astral-sh/ty-pre-commit), active, updated 2026-12-17.

**Why ty over Pyrefly:** both are stable, Rust-based and fast, with LSP and Pydantic support. ty wins on its single-vendor fit with uv and Ruff and on its more fully documented Pydantic model. The risk is that ty 1.0 is only 17 days old. Mitigate by pinning it, and keep Pyrefly as the documented fallback.

## TypeScript

### TypeScript 7 (type check)
- TypeScript 7.0, the native Go port, was announced stable on 2026-07-08. `typescript@latest` on npm is **7.0.2**, and 7.1 is at RC. It ships under the `typescript` package with the `tsc` entry point. `strict` is on by default and the flags deprecated in 6.0 are now hard errors (`baseUrl` and similar). Full builds are typically 8-12x faster. [Announcing TypeScript 7.0](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/), [typescript-go releases](https://github.com/microsoft/typescript-go/releases) (archived 2026-09-01 and folded back into `microsoft/TypeScript`), npm registry.
- `@typescript/native-preview` (`tsgo`) is now obsolete. Use `typescript@7`.
- Run `tsc --noEmit` (or `tsc -b` with project references) per package in CI. Oxlint's `--type-check` only reports on files that Oxlint lints, so the docs still recommend `tsc --noEmit` for a full-project check. [Oxlint type-aware docs](https://oxc.rs/docs/guide/usage/linter/type-aware.html)

### Linters compared

| Tool | Version / status | Type-aware | React / Tailwind | Notes |
|---|---|---|---|---|
| **Oxlint** | 1.98.0 (2026-12-14) | **Stable** since 2026-07-22 (tsgolint v7 on TS 7.0.2): 59 of 61 typescript-eslint type-aware rules; docs now say 60/62. `--type-check` adds TS errors from the same program. New `tsrs` Rust backend (2026-11-17) is up to 5x faster than tsgolint | React rules (e.g. `react/exhaustive-deps`), import, jsx-a11y; JS plugins (alpha, 2026-03) | Breaking changes still ship in minors, so pin. Legacy `tsconfig` options such as `baseUrl` are unsupported |
| Biome lint | 2.6.11 (2026-12-12), stable | Own inference engine (`types` domain), not tsc; rewritten in 2.6 to run on demand. Growing rule set (`noMisusedPromises`, `noFloatingPromises`, ...) | `react` domain auto-enables from deps; Tailwind rules all **nursery** | 500+ rules; one tool for lint and format |
| ESLint + typescript-eslint | ESLint 10.17.0, typescript-eslint 8.76.0 | Full, via the TS compiler API | Widest plugin ecosystem | Legacy generation; 12-18x slower than tsgolint on large repos |

Sources: [oxc releases](https://github.com/oxc-project/oxc/releases), [Type-Aware Linting Stable](https://oxc.rs/blog/2026-07-22-type-aware-linting-stable), [Faster type-aware linting with tsrs](https://oxc.rs/blog/2026-11-17-faster-type-aware-linting-with-tsrs.html), [Oxlint type-aware docs](https://oxc.rs/docs/guide/usage/linter/type-aware.html), [Biome releases](https://github.com/biomejs/biome/releases), [Biome v2.6 post](https://biomejs.dev/blog/biome-v2-6/), [Biome domains](https://biomejs.dev/linter/domains/), [Biome rules](https://biomejs.dev/linter/rules/), npm registry.

### Formatters compared

| Tool | Version / status | Tailwind class sorting | Notes |
|---|---|---|---|
| **Oxfmt** | 0.83.0 (2026-12-14); **beta** since 2026-02-24, no 1.0 yet | **Built-in**, no plugin (`sortTailwindcss` option) | 100% Prettier JS/TS conformance (about 99% across all files); built-in import sorting; also CSS/SCSS/JSON/MD/YAML/HTML; >30x Prettier, about 3x Biome |
| Biome formatter | 2.6.11, stable | `useTailwindSortedClasses` is a **nursery lint rule** (Tailwind v4 semantics), not a formatter feature | Markdown about 92% Prettier-compatible, YAML 100% |
| Prettier + `prettier-plugin-tailwindcss` | 3.10.3 / 0.8.1 | Official Tailwind plugin | Legacy generation; slow |

Sources: [Oxfmt docs](https://oxc.rs/docs/guide/usage/formatter.html), [Oxfmt Beta](https://oxc.rs/blog/2026-02-24-oxfmt-beta), [Biome v2.6 post](https://biomejs.dev/blog/biome-v2-6/), npm registry.

### Why oxlint + oxfmt over Biome
- The type-aware rules run on the real TypeScript 7 checker (tsgolint/tsrs) instead of Biome's own partial inference. That gives typescript-eslint parity on the rules that matter most for async code (`no-floating-promises`, `no-misused-promises`, `no-unnecessary-condition`).
- Tailwind class sorting is a first-class formatter feature in Oxfmt, while in Biome it is still a nursery lint rule. shadcn/ui code is dense with Tailwind classes.
- The trade-off is that Oxfmt is still beta (0.x) and Oxlint ships breaking changes in minors. Pin both. If Oxfmt churn bites, the fallback is Biome as a single stable tool for both lint and format, accepting weaker type-aware linting.

### bun / shadcn / React compatibility
- All three tools are plain npm packages and run under `bunx`/`bun run`. None of them depends on Node-specific APIs in its CLI path. (This was inferred from their native-binary distribution and not tested here.)
- The shadcn/ui changelog does not mention a preferred linter or formatter. [shadcn changelog](https://ui.shadcn.com/docs/changelog)
- TS 7 drops `baseUrl`. shadcn's documented `@/*` alias must therefore be declared with `paths` only (no `baseUrl`), which TS 7 and both Oxlint backends require.

## Hooks (prek) and CI

- **prek** v0.6.1 (2026-12-07) is a Rust drop-in for pre-commit. It reads `.pre-commit-config.yaml` or native `prek.toml`, has built-in workspace/monorepo support, and provides `repo: builtin` offline hooks. It uses uv for Python hook environments. [prek docs](https://prek.j178.dev/)
- Official hook repos, all active in Dec 2026:
  - [`astral-sh/ruff-pre-commit`](https://github.com/astral-sh/ruff-pre-commit) (`ruff-check`, `ruff-format`)
  - [`astral-sh/ty-pre-commit`](https://github.com/astral-sh/ty-pre-commit)
  - [`oxc-project/mirrors-oxlint`](https://github.com/oxc-project/mirrors-oxlint) (`language: node`, pinned `oxlint@1.98.0`)
  - [`oxc-project/mirrors-oxfmt`](https://github.com/oxc-project/mirrors-oxfmt)
  - [`biomejs/pre-commit`](https://github.com/biomejs/pre-commit) (fallback)
- Recommendation (proposed here): use `local` hooks (`uv run ruff ...`, `bunx oxlint ...`) so that hooks, editor and CI share one pinned version from `uv.lock`/`bun.lock`. Mirror repos duplicate the version pin.
- Whole-project type checks (`ty check`, `tsc --noEmit`) belong in CI, and in pre-push at most. Every tool here is native Rust or Go, so even full-repo runs take seconds. The vendors' own benchmarks put ty at 10-100x faster than mypy/Pyright, tsgolint at 12-18x faster than typescript-eslint, and Oxfmt at >30x faster than Prettier.

## Open questions surfaced
- **Oxfmt Tailwind sorting inside `cn()`/`cva()` calls:** whether Oxfmt sorts classes inside shadcn's `cn(...)` helper arguments, or only inside `className` attributes, is not confirmed from the docs. Verify this in a prototype before locking it in.
- **ty version-bump policy:** ty minor releases may add new errors. Decide whether dependency bumps (Renovate/Dependabot) are allowed to break CI or should be gated.
- **Ruff preview mode:** decide whether to adopt the preview rule categories (correctness/suspicious/...) or stay on explicit codes until they stabilize.
