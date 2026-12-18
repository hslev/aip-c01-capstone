# Coding standards

The rules every change is held to. `/code-review` and implementing agents read this file.

**Rule format:** one line stating the rule, then one line of *why*, then a tag:

- `[tool: <gate>]`: `mise run check` fails when the rule is broken. Each tool-enforced rule has a planted-violation fixture under `backend/tooling/repo-checks/planted/`.
- `[review]`: tools can't check it; `/code-review` does.

Named fallback tools (what to switch to if a pick fails us) are listed per area, never configured.

## Structure

- Every backend package sits at exactly `backend/<group>/<package>`; a group is a context, `shared` or `tooling`.
  *Why:* uv members, mise `config_roots` and test paths each use one glob, so adding a package never edits a glob. [tool: uv workspace + mise `config_roots` glob]
- `backend/shared/` holds only `platform` (import name `capstone_platform`) and `contracts`.
  *Why:* no shared kernel; `platform` would shadow the standard library module. [review]
- A context `core` has exactly the layers `domain`, `application`, `adapters`; entrypoints live in deployable packages.
  *Why:* see `docs/adr/0001-repo-structure-by-language-with-context-deployables.md`. [review]
- One deployable package per distinct dependency set, not one per Lambda.
  *Why:* each zip holds only its own dependency closure. [review]
- Every package answers to the shared task names `fmt`, `lint`, `typecheck`, `test`, `build`, `check`; a package's `mise.toml` only lists the tasks that apply to it.
  *Why:* `mise run --affected //...:<task>` works the same everywhere. [tool: `[monorepo.task_defaults]`]

## Python

- Code passes `ruff check` and `ruff format --check` with the root config.
  *Why:* one style and one rule set across packages. [tool: Ruff in `check` and prek]
- Every tool is pinned to an exact version in `mise.toml` or `uv.lock`.
  *Why:* local machines and CI run the same binaries. [review]

## TypeScript

- TypeScript is frontend only: Vite + React 19 + TanStack Router/Query, React Compiler on; one folder per context (`claims/`, `portfolio/`), shadcn components in `shared/ui/`.
  *Why:* a static SPA suits CloudFront and the strict CSP; Router type-checks routes and search params; Query is the one server-data cache. [review]
- Every package extends `frontend/tsconfig.base.json` (`strict`, `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`, `noImplicitOverride`, `noFallthroughCasesInSwitch`, `verbatimModuleSyntax`, `erasableSyntaxOnly`) and passes `tsc`.
  *Why:* out-of-range reads, `undefined`-vs-missing and type-only imports become compile errors; no `enum`/`namespace` runtime code. [tool: `tsc` in `check`]
- Code passes Oxlint type-aware with `--deny-warnings` and `frontend/.oxlintrc.json` (explicit categories and plugins, complexity rules as errors).
  *Why:* an explicit select, like Ruff's, so upgrades never silently add or drop rules. [tool: Oxlint in `check` and prek]
- Never `any`; take `unknown` at edges and narrow or parse it.
  *Why:* `any` switches the type checker off. [tool: Oxlint `no-explicit-any`]
- Named exports only; tool config files (`*.config.ts`) are the one exception.
  *Why:* names stay identical wherever they're imported, so search, rename and auto-import work. [tool: Oxlint `import/no-default-export`]
- No non-null assertions (`x!`), floating promises or non-exhaustive `switch`es over unions; end a `switch` with `satisfies never`.
  *Why:* each hides a runtime failure the compiler could have caught. [tool: Oxlint]
- `type` over `interface` (module augmentation excepted).
  *Why:* one way to declare shapes; `interface` merges same-named declarations silently. [tool: Oxlint `consistent-type-definitions`]
- No `dangerouslySetInnerHTML`.
  *Why:* model output is untrusted; raw HTML is an XSS hole. [tool: Oxlint `react/no-danger`]
- kebab-case filenames.
  *Why:* matches shadcn's files and is safe on case-insensitive filesystems. [tool: Oxlint `unicorn/filename-case`]
- Every inline `oxlint-disable` names its rule and gives a reason after `--`.
  *Why:* an exception without a reason can't be reviewed or removed. [review]
- Code passes `oxfmt --check`; Tailwind classes are sorted, also inside `cn()`, `cva()` and `clsx()`.
  *Why:* class order never shows up in diffs. [tool: Oxfmt in `check` and prek]
- shadcn components in `shared/ui/` are our code: same rules; if one trips a rule, add a narrow per-folder override with a reason in `.oxlintrc.json`, never inline disables. Add them with the mise-pinned `shadcn` CLI.
  *Why:* we edit these components; unchecked code is where bugs hide. [review]
- No manual `useMemo`/`useCallback`/`React.memo` unless a profile shows the need.
  *Why:* the React Compiler memoizes automatically. [review]
- No `React.FC`; type props on the function parameter.
  *Why:* plain functions are simpler to read and type. [review]
- Branded IDs (`type ClaimId = string & { __brand: "ClaimId" }`) and discriminated unions over loose strings.
  *Why:* passing a `PolicyId` where a `ClaimId` is expected becomes a compile error. [review]
- Exact versions only, pinned through the root `package.json` catalog; one committed `bun.lock`; packages younger than 7 days aren't installed; install scripts run only for packages in the reviewed `trustedDependencies` allowlist.
  *Why:* reproducible installs, and a window for malicious releases to be caught before we take them. [tool: `bunfig.toml` `exact`, `minimumReleaseAge`; `bun install --frozen-lockfile` in `check`]

Named fallbacks: Biome (lint and format), Valibot (if Zod's bundle size hurts).

## IaC

<!-- Filled by the IaC gates ticket. -->

## Security

<!-- Filled by the security gates ticket. -->

## Testing

- A gate counts only once a planted-violation fixture proves it fails and names the rule.
  *Why:* a gate that can't fail is decoration. [tool: `repo-checks` planted-violation suite]

## Contracts

<!-- Filled by the contracts ticket. -->

## Cost

<!-- Filled by the cost and review-rules tickets. -->
