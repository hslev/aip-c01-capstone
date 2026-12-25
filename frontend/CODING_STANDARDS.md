# Frontend coding standards

The rules every change under `frontend/` is held to. Rule format, IDs and the rules that span every area: [root `CODING_STANDARDS.md`](../CODING_STANDARDS.md).

## TypeScript

- **`ts-frontend-only`** · TypeScript is frontend only: Vite + React 19 + TanStack Router/Query, React Compiler on; one folder per context (`claims/`, `portfolio/`), shadcn components in `shared/ui/`.
  - *Why:* a static SPA suits CloudFront and the strict CSP; Router type-checks routes and search params; Query is the one server-data cache.
  - *Enforced:* review
- **`tsconfig-strict`** · Every package extends `frontend/tsconfig.base.json` (`strict`, `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`, `noImplicitOverride`, `noFallthroughCasesInSwitch`, `verbatimModuleSyntax`, `erasableSyntaxOnly`) and passes `tsc`.
  - *Why:* out-of-range reads, `undefined`-vs-missing and type-only imports become compile errors; no `enum`/`namespace` runtime code.
  - *Enforced:* `tsc` in `check` · fixture `planted/tsc-type-error`
- **`oxlint-clean`** · Code passes Oxlint type-aware with `--deny-warnings` and `frontend/.oxlintrc.json` (explicit categories and plugins, complexity rules as errors).
  - *Why:* an explicit select, like Ruff's, so upgrades never silently add or drop rules.
  - *Enforced:* Oxlint in `check` and prek · fixture `planted/oxlint-floating-promise`
- **`no-any`** · Never `any`; take `unknown` at edges and narrow or parse it.
  - *Why:* `any` switches the type checker off.
  - *Enforced:* Oxlint `no-explicit-any` · fixture `planted/oxlint-explicit-any`
- **`named-exports`** · Named exports only; tool config files (`*.config.ts`) are the one exception.
  - *Why:* names stay identical wherever they're imported, so search, rename and auto-import work.
  - *Enforced:* Oxlint `import/no-default-export` · fixture `planted/oxlint-default-export`
- **`no-hidden-runtime-failures`** · No non-null assertions (`x!`), floating promises or non-exhaustive `switch`es over unions; end a `switch` with `satisfies never`.
  - *Why:* each hides a runtime failure the compiler could have caught.
  - *Enforced:* Oxlint · fixture `planted/oxlint-non-null-assertion` · fixture `planted/oxlint-floating-promise` · fixture `planted/oxlint-non-exhaustive-switch`
- **`type-over-interface`** · `type` over `interface` (module augmentation excepted).
  - *Why:* one way to declare shapes; `interface` merges same-named declarations silently.
  - *Enforced:* Oxlint `consistent-type-definitions` · fixture `planted/oxlint-interface`
- **`no-dangerously-set-inner-html`** · No `dangerouslySetInnerHTML`.
  - *Why:* model output is untrusted; raw HTML is an XSS hole.
  - *Enforced:* Oxlint `react/no-danger` · fixture `planted/oxlint-no-danger`
- **`kebab-case-files`** · kebab-case filenames.
  - *Why:* matches shadcn's files and is safe on case-insensitive filesystems.
  - *Enforced:* Oxlint `unicorn/filename-case` · fixture `planted/oxlint-filename-case`
- **`oxlint-disable-reason`** · Every inline `oxlint-disable` names its rule and gives a reason after `--`.
  - *Why:* an exception without a reason can't be reviewed or removed.
  - *Enforced:* review
- **`oxfmt-clean`** · Code passes `oxfmt --check`; Tailwind classes are sorted, also inside `cn()`, `cva()` and `clsx()`.
  - *Why:* class order never shows up in diffs.
  - *Enforced:* Oxfmt in `check` and prek · fixture `planted/oxfmt-unsorted-cn`
- **`shadcn-is-our-code`** · shadcn components in `shared/ui/` are our code: same rules; if one trips a rule, add a narrow per-folder override with a reason in `.oxlintrc.json`, never inline disables. Add them with the mise-pinned `shadcn` CLI.
  - *Why:* we edit these components; unchecked code is where bugs hide.
  - *Enforced:* review
- **`no-manual-memo`** · No manual `useMemo`/`useCallback`/`React.memo` unless a profile shows the need.
  - *Why:* the React Compiler memoizes automatically.
  - *Enforced:* review
- **`no-react-fc`** · No `React.FC`; type props on the function parameter.
  - *Why:* plain functions are simpler to read and type.
  - *Enforced:* review
- **`workspace-package-when-shared`** · Code shared by two or more deployables (generated clients, contract types) lives in a bun workspace package such as `frontend/api-client`; everything else is a folder module in `web`.
  - *Why:* packages cost config; folders are enough inside one app (#28 §8).
  - *Enforced:* review
- **`branded-ids`** · Branded IDs and discriminated unions over loose strings; a branded ID comes from a Zod schema's `.brand<"ClaimId">()`, never an `as` cast.
  - *Why:* passing a `PolicyId` where a `ClaimId` is expected becomes a compile error, mirroring the Python `NewType`s.
  - *Enforced:* review
- **`bun-exact-versions`** · Exact versions only, pinned through the root `package.json` catalog; one committed `bun.lock`; packages younger than 7 days aren't installed; install scripts run only for packages in the reviewed `trustedDependencies` allowlist.
  - *Why:* reproducible installs, and a window for malicious releases to be caught before we take them.
  - *Enforced:* `bunfig.toml` `exact`, `minimumReleaseAge`; `bun install --frozen-lockfile` in `check` (no fixture: see `gates-without-fixtures`)
- **`ts-no-mock`** · Tests import nothing from `mock`, `jest` or `vi` in `bun:test`; a feature's fake implements its api type.
  - *Why:* mocks assert on calls, fakes on behaviour (#33).
  - *Enforced:* Oxlint `no-restricted-imports` · fixture `planted/oxlint-mock-module`
- **`journeys-under-csp`** · `check` builds the production bundle and runs the faked Playwright journeys on it under the production CSP (`frontend/web/security-headers.json`); a journey fails on any `securitypolicyviolation` event or a serious/critical axe finding.
  - *Why:* the CSP and basic accessibility are tested, not hoped for, and only the built bundle shows what the CSP will block.
  - *Enforced:* `build`, `test:e2e` in `check` · fixture `planted/csp-inline-script`
- **`package-alias-and-code-routes`** · Each package's `tsconfig.json` maps its own `@/*` to its `src/`; routes are code-based (`createRoute` in `router.tsx`), not file-based; shadcn's theme variables live in `src/styles/app.css`.
  - *Why:* a per-package alias keeps `@/` meaning "this package" in a workspace; code routes need no generator or plugin; the theme stays in one stylesheet the CSP allows.
  - *Enforced:* review

### Import boundaries (TypeScript)

Each rule below is a dependency-cruiser rule in `frontend/web/.dependency-cruiser.cjs`, named as quoted, all at `error` with no baseline; `mise run //frontend/web:depcruise` runs them from `check` and prek.

- **`no-deep-import`** · "no-deep-import": a folder is a deep module; its interface is its root files (`index.ts` and other root files), its subfolders are private to it. `src/` and `src/shared/` are containers: `shared/ui/` is a module.
  - *Why:* callers depend on the interface, so the implementation can change freely.
  - *Enforced:* dependency-cruiser · fixture `planted/depcruise-deep-import`
- **`features-independent`** · "features-independent": feature folders (every top-level `src/` folder except `shared/` and `styles/`) never import each other; "shared-not-to-features": `shared/` never imports a feature.
  - *Why:* contexts stay independent in the UI too; shared code can't grow feature knowledge.
  - *Enforced:* dependency-cruiser · fixture `planted/depcruise-feature-imports-feature` · fixture `planted/depcruise-shared-imports-feature`
- **`layers-ui-state-api`** · "layers-ui-state-api": inside a feature, `ui/` → `state/` or `hooks/` → `api/`; never upward, and `ui/` never skips to `api/` (a test in `ui/` reaches the fake through the feature's `index.ts`). A feature's `api/` declares its api type and gets its provider and hook from `@/shared/api`'s `createApiContext`. "only-api-imports-api-client": only `api/` imports `@capstone/api-client` (generated clients, contract types).
  - *Why:* server data flows through TanStack Query hooks, and API responses are parsed in one layer.
  - *Enforced:* dependency-cruiser · fixture `planted/depcruise-ui-imports-api` · fixture `planted/depcruise-ui-imports-api-client`
- **`no-runtime-cycle`** · "no-runtime-cycle": no import cycles, except through `import type`.
  - *Why:* a runtime cycle means two modules are really one; type imports are erased.
  - *Enforced:* dependency-cruiser · fixture `planted/depcruise-runtime-cycle`
- **`not-to-unresolvable`** · "not-to-unresolvable": every import resolves.
  - *Why:* an import that doesn't resolve is invisible to every other rule.
  - *Enforced:* dependency-cruiser (shares the dependency-cruiser fixtures)
- **`depcruise-not-vacuous`** · The gate fails if depcruise cruised 0 modules. depcruise needs a TypeScript compiler with a JS API (it supports `<7` and `>=7.1`): root `package.json` `packageExtensions` gives it `typescript@6.0.3`, since the workspace's TS 7.0 has none.
  - *Why:* without a compiler depcruise skips every `.ts` file and passes vacuously.
  - *Enforced:* `depcruise` task · fixture `planted/depcruise-zero-modules`

## Review-only rules

Rules no tool can check. `/code-review` holds every change to them.

### TypeScript

- **`query-is-the-cache`** · TanStack Query is the one cache for server data; no global store unless a real need appears.
  - *Why:* most "global state" here is server data, which Query already owns.
  - *Enforced:* review
- **`parse-api-responses`** · API responses are parsed with the generated Zod schemas in the `api` layer, never cast.
  - *Why:* TypeScript types vanish at runtime; only parsing proves the server sent what we think.
  - *Enforced:* review
- **`zod-every-input`** · Forms, runtime config and route search params are validated with Zod 4, and `z.config({ jitless: true })` runs at startup.
  - *Why:* every input is checked, and Zod's JIT probe would trip the strict CSP.
  - *Enforced:* review
- **`api-error-union`** · The `api` layer maps HTTP errors into a typed union with the six error categories as `kind`; business outcomes stay return values; each route has an error boundary.
  - *Why:* the UI handles failures by category, and one route crashing doesn't blank the app.
  - *Enforced:* review
- **`runtime-config-json`** · Runtime config comes only from `/config.json`, parsed with Zod at startup, and holds public identifiers only.
  - *Why:* one build artefact deploys to every environment, with values flowing from OpenTofu.
  - *Enforced:* review
- **`dev-ui-bottom-right`** · Developer-only UI (the Dev Panel's collapsed button, with its sheet sliding in from the right) anchors to the bottom-right corner at every viewport; toasts go top-right, so nothing else lands in that corner. Toasts are written by hand (`src/claims/ui/review-toast.tsx`): sonner puts a `<style>` into the page, which the production CSP blocks.
  - *Why:* developers look for dev tools bottom-right; toasts would otherwise share the corner ([ADR](../docs/adr/0006-dev-ui-bottom-right-toasts-top-right.md)).
  - *Enforced:* review

### Security

- **`model-output-renderer`** · Model output renders only through `@/shared/model-output`, as sanitised markdown (`react-markdown` without `rehype-raw`, so raw HTML stays text).
  - *Why:* model output is untrusted and may carry injected HTML; one renderer means one place to get it right.
  - *Enforced:* review
- **`model-output-no-beacons`** · Rendered model output has images disabled, `https:`-only links with `rel="noopener noreferrer"` and `target="_blank"`, and code blocks as plain text.
  - *Why:* a prompt-injected image URL leaks data the moment it renders.
  - *Enforced:* review
- **`hostile-output-test`** · Every model-output renderer has a hostile-output component test (script tags, `javascript:` links, image beacons).
  - *Why:* the sanitising is tested, not assumed.
  - *Enforced:* review
- **`tokens-in-memory`** · Auth tokens live in an in-memory `KeyValueStorage` (or Amplify cookie storage), never in `localStorage`.
  - *Why:* tokens never touch persistent JS-readable storage.
  - *Enforced:* review
- **`no-inline-scripts-or-styles`** · The build emits no inline scripts or styles, and every new UI dependency is checked for injected `<style>` tags or `eval`.
  - *Why:* the strict CSP forbids both.
  - *Enforced:* review

### Testing

- **`fake-api-provider`** · Frontend tests inject an in-memory fake `api` (e.g. `createFakeClaimsApi`) through the feature's provider, rendered with `web/test/render.tsx`; no MSW.
  - *Why:* the same fake backs component tests, faked Playwright journeys and demo mode.
  - *Enforced:* review
