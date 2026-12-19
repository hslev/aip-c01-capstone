# Coding standards

The rules every change is held to. `/code-review` and implementing agents read this file.

**Rule format:** one line stating the rule, then one line of *why*, then a tag:

- `[tool: <gate>]`: `mise run check` fails when the rule is broken. Each gate has at least one planted-violation fixture under `backend/tooling/repo-checks/planted/`; Testing lists the rules that have none of their own, and why.
- `[review]`: tools can't check it; `/code-review` does.

Named fallback tools (what to switch to if a pick fails us) are listed once, under Review-only rules > Named fallbacks, never configured.

## Structure

- Every backend package sits at exactly `backend/<group>/<package>`; a group is a context, `shared` or `tooling`.
  *Why:* uv members, mise `config_roots` and test paths each use one glob, so adding a package never edits a glob. [tool: uv workspace + mise `config_roots` glob]
- `backend/shared/` holds only `platform` (import name `capstone_platform`) and `contracts`.
  *Why:* no shared kernel; `platform` would shadow the standard library module. [review]
- A context `core` has exactly the layers `domain`, `application`, `adapters`; entrypoints live in deployable packages.
  *Why:* see `docs/adr/0001-repo-structure-by-language-with-context-deployables.md`. [tool: import-linter `exhaustive` layers]
- One deployable package per distinct dependency set, not one per Lambda.
  *Why:* each zip holds only its own dependency closure. [review]
- Every package answers to the shared task names `fmt`, `lint`, `typecheck`, `test`, `build`, `check`; a package's `mise.toml` only lists the tasks that apply to it.
  *Why:* `mise run --affected //...:<task>` works the same everywhere. [tool: `[monorepo.task_defaults]`]
- Repo-wide gates sit in the root `mise.toml`: `lint-root` (Ruff and ty over root-level files such as `conftest.py`, which no package covers) and `root-config`, a no-op every project `check` depends on, so a root-file change re-runs every `check` under `--affected`.
  *Why:* root files sit outside every package, and mise's `--affected` doesn't fan a root change out on its own. [tool: `lint-root` in `check`; `root-config`: review]

### Import boundaries (Python)

Each rule below is an import-linter contract in the root `pyproject.toml`, named as quoted; `mise run lint-imports` runs them all, from `check` and prek.

- "Context core layers point inward": in a context `core`, `adapters` → `application` → `domain` only, and no other top-level folders (`exhaustive`).
  *Why:* the domain stays a functional core that knows nothing of I/O or delivery. [tool: import-linter]
- "Contexts are independent": `claims_handling` and `portfolio_analytics` never import each other.
  *Why:* no shared kernel; contexts talk only through `contracts` events. [tool: import-linter]
- "Private modules are imported only from their own package": `_internal/` and `_`-prefixed modules are imported only from inside their parent package; a module's interface is its `__init__.py` (with `__all__`) and its non-underscore root files.
  *Why:* deep modules: callers depend on the interface, so the implementation can change freely. [tool: import-linter]
- Tests are in scope: each package's tests are a uniquely named root package (`<import_name>_tests`), so the rules above apply to them; a test of an internal seam is colocated in the module (`_internal/test_*.py`), never an exemption.
  *Why:* tests that reach internals break on every refactor. [tool: import-linter]
- "Sibling modules form no cycles": sibling modules within any package never import each other in a cycle.
  *Why:* a cycle means two modules are really one; split or merge them. [tool: import-linter]
- "Domain stays free of I/O and framework libraries": `domain` never imports `boto3`, `botocore`, `pydantic`, `strands` or `aws_lambda_powertools`; "Application layer does not use pydantic".
  *Why:* the domain is pure and synchronous; validation libraries belong at the edges. [tool: import-linter]
- "Only adapters and entrypoints import contracts and capstone_platform"; "Shared packages never import a context or tooling"; "capstone_platform never imports contracts".
  *Why:* published language and technical helpers stay at the edges and never grow domain knowledge. [tool: import-linter]
- "Deployable entrypoints sit above their core"; "Deployables call application, never domain": deployables sit in a layer above their context's `core` as independent siblings and never import `<ctx>.domain` directly (a tooling deployable such as `cost_guard` carries its own core, with `entrypoints` on top); each new deployable adds itself to `root_packages` and those contracts (recipe in the root `pyproject.toml`).
  *Why:* entrypoints call use cases, so domain changes don't ripple into handlers. [tool: import-linter]
- Tooling (`evals`, `claimgen`, `cost_guard`) never imports a context or deployable, and contexts and deployables never import tooling; "Tooling packages are independent"; `claimgen` never imports `contracts`.
  *Why:* evals measure what is deployed (black-box), and claimgen's Source Record stays its own model. [tool: import-linter]
- No baseline: `ignore_imports` starts empty, each entry carries an inline comment saying why, and `unmatched_ignore_imports_alerting = "error"` fails stale entries.
  *Why:* exceptions stay visible and die with the code that needed them. [tool: import-linter]

## Python

- Code passes `ruff check` and `ruff format --check` with the root `ruff.toml`, the only Ruff config.
  *Why:* one style and one rule set across packages. [tool: Ruff in `check` and prek]
- Ruff selects exactly the agreed stable codes `E W F I N UP B A C4 C90 DTZ T20 PT RET SIM TID TC ARG PTH ERA PL RUF ASYNC S BLE TRY EM G FBT PERF D ANN PGH`, never `ALL`, never `preview`.
  *Why:* explicit stable codes mean a Ruff upgrade never changes the rules silently. [tool: config guard]
- The only per-file ignore is `S101` in `backend/*/*/tests/**`; no `ignore`/`extend-ignore`; no nested `ruff.toml` or `[tool.ruff]`.
  *Why:* every other exception is an inline, expiring suppression that review can see. [tool: config guard]
- Line length 88; Google-style docstrings on public modules, classes and functions (tests included); `_internal/` and `_`-prefixed modules are exempt.
  *Why:* docstrings say *what* and *why* at the interface; types already say the rest. [tool: Ruff `D`, config guard]
- Complexity limits stay at Ruff's defaults and fail the build: `C901` (10), `PLR0911` (6 returns), `PLR0912` (12 branches), `PLR0915` (50 statements). No module-length cap.
  *Why:* small functions without pushing shallow module splits (#38). [tool: Ruff, config guard]
- Never import `anyio`, Powertools `Tracer`/`aws_lambda_powertools.tracing` or `aws_xray_sdk`.
  *Why:* stdlib asyncio is the house async API; tracing is OpenTelemetry. [tool: Ruff `TID251`]
- No `unittest.mock`; use an in-memory fake. An unavoidable third-party edge may suppress `TID251` inline with its reason.
  *Why:* mocks drift from real behaviour; fakes are shared and kept honest (#33). [tool: Ruff `TID251` + suppression guard]
- ty passes with every rule an error (`ty.toml`: `[rules] all = "error"`, no overrides, no nested ty config).
  *Why:* type errors block the build, not just the editor. [tool: ty in `typecheck`, prek, config guard]
- Every inline suppression names its rule, a reason and an expiry date: `# noqa: S603 -- <why> (expires YYYY-MM-DD)`, same for `# ty: ignore[<rule>]`. It is valid through that date. Blanket `# noqa`/`# type: ignore` are banned.
  *Why:* exceptions can't become permanent; renewing one is a visible decision. [tool: suppression guard, Ruff `PGH`, `RUF100`]
- Every tool is pinned to an exact version: binaries in `mise.toml`; Ruff and ty in the root uv `dev` group (`uv.lock`), run through `uv run`, and bumped together by one Dependabot group.
  *Why:* local machines, CI and the editor run the same versions, and a Ruff bump that changes a rule lands with the ty bump it was tested with. [review]
- Error category classes keep ADR 0003's names (`InvalidInput`, `NotFound`, `Conflict`, `Forbidden`, `Unavailable`, `UpstreamFailed`) without an `Error` suffix; every leaf and context base ends in `Error`. The six names are Ruff `N818`'s `extend-ignore-names`, nothing else is.
  *Why:* callers and Step Functions match on the category names, which read as outcomes. [tool: Ruff `N818`, config guard]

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
- Code shared by two or more deployables (generated clients, contract types) lives in a bun workspace package such as `frontend/api-client`; everything else is a folder module in `web`.
  *Why:* packages cost config; folders are enough inside one app (#28 §8). [review]
- Branded IDs and discriminated unions over loose strings; a branded ID comes from a Zod schema's `.brand<"ClaimId">()`, never an `as` cast.
  *Why:* passing a `PolicyId` where a `ClaimId` is expected becomes a compile error, mirroring the Python `NewType`s. [review]
- Exact versions only, pinned through the root `package.json` catalog; one committed `bun.lock`; packages younger than 7 days aren't installed; install scripts run only for packages in the reviewed `trustedDependencies` allowlist.
  *Why:* reproducible installs, and a window for malicious releases to be caught before we take them. [tool: `bunfig.toml` `exact`, `minimumReleaseAge`; `bun install --frozen-lockfile` in `check`]
- Tests import nothing from `mock`, `jest` or `vi` in `bun:test`; a feature's fake implements its api type.
  *Why:* mocks assert on calls, fakes on behaviour (#33). [tool: Oxlint `no-restricted-imports`]
- `check` builds the production bundle and runs the faked Playwright journeys on it under the production CSP (`frontend/web/security-headers.json`); a journey fails on any `securitypolicyviolation` event or a serious/critical axe finding.
  *Why:* the CSP and basic accessibility are tested, not hoped for, and only the built bundle shows what the CSP will block. [tool: `build`, `test:e2e` in `check`]
- Each package's `tsconfig.json` maps its own `@/*` to its `src/`; routes are code-based (`createRoute` in `router.tsx`), not file-based; shadcn's theme variables live in `src/styles/app.css`.
  *Why:* a per-package alias keeps `@/` meaning "this package" in a workspace; code routes need no generator or plugin; the theme stays in one stylesheet the CSP allows. [review]

### Import boundaries (TypeScript)

Each rule below is a dependency-cruiser rule in `frontend/web/.dependency-cruiser.cjs`, named as quoted, all at `error` with no baseline; `mise run //frontend/web:depcruise` runs them from `check` and prek.

- "no-deep-import": a folder is a deep module; its interface is its root files (`index.ts` and other root files), its subfolders are private to it. `src/` and `src/shared/` are containers: `shared/ui/` is a module.
  *Why:* callers depend on the interface, so the implementation can change freely. [tool: dependency-cruiser]
- "features-independent": feature folders (every top-level `src/` folder except `shared/` and `styles/`) never import each other; "shared-not-to-features": `shared/` never imports a feature.
  *Why:* contexts stay independent in the UI too; shared code can't grow feature knowledge. [tool: dependency-cruiser]
- "layers-ui-state-api": inside a feature, `ui/` → `state/` or `hooks/` → `api/`; never upward, and `ui/` never skips to `api/` (a test in `ui/` reaches the fake through the feature's `index.ts`). A feature's `api/` declares its api type and gets its provider and hook from `@/shared/api`'s `createApiContext`. "only-api-imports-api-client": only `api/` imports `@capstone/api-client` (generated clients, contract types).
  *Why:* server data flows through TanStack Query hooks, and API responses are parsed in one layer. [tool: dependency-cruiser]
- "no-runtime-cycle": no import cycles, except through `import type`.
  *Why:* a runtime cycle means two modules are really one; type imports are erased. [tool: dependency-cruiser]
- "not-to-unresolvable": every import resolves.
  *Why:* an import that doesn't resolve is invisible to every other rule. [tool: dependency-cruiser]
- The gate fails if depcruise cruised 0 modules. depcruise needs a TypeScript compiler with a JS API (it supports `<7` and `>=7.1`): root `package.json` `packageExtensions` gives it `typescript@6.0.3`, since the workspace's TS 7.0 has none.
  *Why:* without a compiler depcruise skips every `.ts` file and passes vacuously. [tool: `depcruise` task]

## IaC

- OpenTofu code lives in `infra/stacks/<stack>/` (one state each, one folder per stack, no workspaces) and a flat `infra/modules/<module>/`.
  *Why:* small state-isolated stacks limit blast radius; one config root holds every IaC gate. [review]
- OpenTofu files use `.tf` / `.tftest.hcl` only; no `.tofu` files.
  *Why:* tflint and trivy silently skip `.tofu`, so it would hide code from every gate. [tool: `no-tofu-files` in `//infra:lint`]
- `required_version = "~> 1.13"` and `hashicorp/aws ~> 6.75`; the exact binary is pinned in mise and `.terraform.lock.hcl` is committed with `darwin_arm64` + `linux_amd64` hashes.
  *Why:* the same provider build runs locally and in CI; bumps are deliberate. [tool: `tofu init -lockfile=readonly` in `//infra:validate`]
- Code passes `tofu fmt -check`, `tofu validate` and tflint (`recommended` + `tflint-ruleset-aws`).
  *Why:* one style; catches invalid references and AWS-specific mistakes before plan. [tool: `//infra:lint`, `//infra:validate`, prek]
- No HIGH or CRITICAL trivy finding; a suppression is `#trivy:ignore:<id> -- <why> (expires YYYY-MM-DD)` on the line above the resource.
  *Why:* misconfigurations block merge, and exceptions expire. [tool: `//infra:scan`, suppression guard]
- Modules never call modules; only stacks compose modules.
  *Why:* keeps the module tree flat and each module a leaf. [tool: `opa_deny_module_call_in_module`]
- Stacks never use `terraform_remote_state` or look up OpenTofu-managed resources by name or tag; a producer writes SSM parameters under `/<project>/<env>/<stack>/<key>` and consumers read its data-only `<stack>-contract` module.
  *Why:* the contract module is the stack's published interface; consumers need `ssm:GetParameter`, not read access to another stack's state. [tool: `opa_deny_terraform_remote_state`; lookups: review]
- Context stacks read only `foundation-contract`; only the `web` stack reads a context's contract.
  *Why:* wiring stays one-way: `bootstrap` → `foundation` → contexts → `web`. [tool: `opa_deny_context_reads_non_foundation_contract`, `opa_deny_context_contract_outside_web`]
- A module is a deep concept (`python-lambda`, `agent-runtime`, ...), never a wrapper around one resource; otherwise inline the resources in the stack, grouped by concern. Modules declare no providers.
  *Why:* a thin wrapper adds an interface without hiding anything. [review]
- Files follow the AWS-PG set: `versions.tf`, `providers.tf` (stacks only), `main.tf` or per-concern files, `variables.tf`, `outputs.tf`, `locals.tf`.
  *Why:* every stack reads the same way. [review]
- Names are snake_case and singular; a module's only resource of a type is named `this` or `main`.
  *Why:* predictable addresses. [tool: tflint `terraform_naming_convention` for snake_case; rest review]
- Multiple instances use string-keyed `for_each`; a 0/1 instance uses `lifecycle { enabled }`, not `count`.
  *Why:* stable addresses when the set changes. [review]
- Variables are typed (`object()` with `optional()`) and carry `validation` where values are constrained.
  *Why:* bad input fails at plan, with a message. [tool: tflint `terraform_typed_variables`; validation: review]
- Refactors use `moved`, `removed` and `import` blocks, never `tofu state` commands.
  *Why:* the change is reviewed and replayed in every environment. [review]
- Every stack's provider sets `allowed_account_ids` and `default_tags` with `Project`, `Environment`, `BoundedContext`, `Stack`, `ManagedBy`.
  *Why:* an apply can't hit the wrong account, and every resource is attributable (and caught by `cost-guard`). [review; `bootstrap`: `tofu test`]
- The backend `key` is `"${var.environment}/<stack>.tfstate"` (early-evaluated; `MISE_ENV` sets `TF_VAR_environment`) with `use_lockfile = true`; per-env sizing lives in `envs/<env>.tfvars`.
  *Why:* switching environment never edits files. [review]
- Stateful resources set `lifecycle { prevent_destroy = true }` (and deletion protection where the service has it), listed in the stack's `tests/destroy_guard/must_survive.txt`.
  *Why:* a bad plan must not delete data or state. [tool: `assert-prevent-destroy.sh` in `//infra:test`]
- Every stack has `tofu test` files under `tests/` using `mock_provider` and `command = plan`; they assert the security properties the stack exists for.
  *Why:* properties are checked offline, without credentials. [tool: `//infra:test`]
- Each module's `README.md` carries a terraform-docs section (inputs, outputs, resources) between its markers; run `mise run //infra:docs` after changing a module's interface.
  *Why:* the README is the module's interface for humans, so it must match the code. [tool: `scripts/module-docs.sh --check` in `//infra:lint`]
- The cost guard denies a role by attaching the `bootstrap` stack's managed policy `<project>-<env>-cost-guard-deny-all` and marking it `CostGuardDenied=true`. Its role may attach or detach only that policy (`iam:PolicyARN` condition) and writes no policy text; the apply role is explicitly denied detaching it, changing or deleting it, and the mark. Never detach or delete them by hand: `cost-guard reset` releases them.
  *Why:* `iam:PutRolePolicy` can write any policy, so a hijacked guard could grant a project role anything; an attach limited to one Deny policy can only deny. [tool: `bootstrap` `tofu test`, `//infra:validate-iam`]
- Third-party modules are wrapped in one of our modules and pinned to an exact version.
  *Why:* the community modules don't cover our services, and a floating version changes infra silently. [review]
- A PR that can change `bootstrap` is planned in CI with the read-only plan role, and the IAM Access Analyzer gate runs on the plan JSON: a planted `iam:PassRole`-on-`*` policy must be blocked first (self-test), then `ERROR`/`SECURITY_WARNING` findings fail, and `check-no-new-access` against `infra/policies/iam-reference.json` is advisory. The apply on `main` runs the same gate before it applies.
  *Why:* an over-broad policy is caught before it exists, and a dead gate fails loudly instead of passing everything (#61). [tool: `//infra:validate-iam` in the `plan` and `apply` workflows, CI only (real AWS); not in `check`, see Testing]
- The plan is a required check on `main` (ruleset `.github/rulesets/main.json`, beside the `ci` checks). Both workflows run on every ready (non-draft) PR or push, and their `changes` job skips the AWS job unless `repo_checks.bootstrap_paths` says the change touches what the plan builds or runs; a new input to the plan goes in its list. When `changes` can't answer, the AWS job runs (fail closed). Fork and Dependabot PRs skip the plan (no environment secrets); the apply on `main` reruns the gate.
  *Why:* a required check must report on every PR, and a path-filtered workflow that never starts reports nothing, so non-infra PRs would wait forever; and a skipped required check passes, so a broken `changes` must not skip the plan. [review; the ruleset is applied by `//infra:bootstrap:dev` stage 10]
- The gate can't see two kinds of policy, so review them: a policy whose JSON is unknown at plan time (it references a resource created in the same plan), and every `aws_lambda_permission` (upstream builds its Resource as an ARN with no partition, region or account, so the vendored config leaves it out).
  *Why:* the tool skips unknown values silently; a passing gate says nothing about them. [review]
- An inline role policy is its own `aws_iam_role_policy`, never an `inline_policy` block on `aws_iam_role`; the gate reads only the former.
  *Why:* a plan fills a role's `inline_policy` with the deployed text, so checking it failed every fix until it was applied, and the CI apply reruns the gate first. [tool: `//infra:lint` (opa `role-inline-policy-block`)]
- `tf-policy-validator` is pinned to an upstream commit (0.0.9 crashes on identity reference policies) and its config is vendored as `infra/policies/iam-validator.yaml` with its changes listed at the top. Move back to a PyPI pin with the first release after 0.0.9, and re-copy the config whenever the pin moves.
  *Why:* the release on PyPI can't run our gate, and a stale config silently diverges from the tool. [review]

## Security

- No secret is ever committed; Betterleaks fails on any finding, at any confidence.
  *Why:* the repo is public, so a committed secret is exposed at once, and there is no GHAS push protection behind us (#32). [tool: Betterleaks in `check` (`//:scan-secrets`) and prek; full history in CI]
- No private key and no file over 500 KiB is committed.
  *Why:* obvious mistakes are cheapest to stop before the commit exists. [tool: prek builtins `detect-private-key`, `check-added-large-files`]
- GitHub workflows pass zizmor offline; medium severity and up fails.
  *Why:* workflows run with repo credentials, so injection and over-broad permissions are real paths in. [tool: zizmor `--offline` in `check` (`//:zizmor`) and prek; online in CI]
- Every action is pinned in `.github/workflows/actions.lock`; rerun `gh actions-lock` after changing any `uses:`.
  *Why:* tags are mutable; the lockfile pins direct and transitive actions to commits (#26). [tool: `gh actions-lock --verify` in CI]
- No workflow holds AWS keys; only a job in a `dev-*` environment may mint an OIDC token or assume a role. A role assumed inside a local composite action counts as the calling job's.
  *Why:* PR CI runs branch code, and the CI roles trust only `environment:` subjects (#29, #54). [tool: workflow guard in `repo-checks`, which follows `./` and `$/` actions]
- No local actions (`.github/actions/`) while the repo has directory symlinks: shared workflow steps are repeated, each copy pointing at the other.
  *Why:* the runner can't stage a `$/` action from a repo with a directory symlink (`.claude/skills`); `./` actions escape `actions.lock`. [review]
- PR workflows run on `opened, synchronize, reopened, ready_for_review`, and every job carries `if: !github.event.pull_request.draft`.
  *Why:* a draft is work in progress; CI minutes and the AWS plan wait until it's marked ready. A skipped required check passes, but a draft can't merge. [review]
- Only a workflow triggered solely by pushes to `main` may use environment `dev-apply`, and `dev-apply` accepts deployments from `main` only.
  *Why:* the apply role trusts the `dev-apply` subject alone, so PR code must never reach it (#61). [tool: workflow guard `workflow-apply-off-main`; branch rule: set by `//infra:bootstrap:dev`]
- No package version younger than 7 days is installed: uv `exclude-newer = "7 days"`, bun `minimumReleaseAge`, Dependabot cooldown, all aligned.
  *Why:* most malicious releases are caught and yanked within days. [tool: uv `exclude-newer` (planted-index test in `repo-checks`)]
- A security fix that can't wait gets a per-package exception in `exclude-newer-package`, with a comment naming the advisory.
  *Why:* the release age must not block a patch for a known vulnerability. [review]
- `UV_MALWARE_CHECK=1` stays set in `mise.toml`; it is never bypassed with `UV_MALWARE_CHECK=0`.
  *Why:* uv checks OSV's malicious-package feed before installing. [review]
- Thresholds: secrets, any finding fails. SCA (`uv audit`, `bun audit` in `//:audit`): any advisory fails, at every severity, fixed or not (stricter than #32, since the tools don't report fix and severity together). Trivy config: HIGH/CRITICAL. IAM validator: `ERROR`, `SECURITY_WARNING`. zizmor: medium and up. Ruff `S`: blocking, `S101` allowed in tests only.
  *Why:* each gate fails on exit code, since there is no SARIF view (#32). [tool: each gate's own flags]
- Every exception uses one tail, `-- <why> (expires YYYY-MM-DD)`, valid through that date: inline `noqa`/`ty: ignore` (Python), `trivy:ignore:<id>` (IaC) and `oxlint-disable*` (TypeScript), each naming its rule. Baseline files (`.trivyignore`, `.gitleaksignore`, `.betterleaksignore`, ...) are banned. An advisory that can't be fixed yet is an `audit-ignores.toml` entry with `id`, `tool`, `reason` and `expires`; an accepted IAM validator finding is one too, with `tool = "iam-validator"`, the finding code as `id` and the exact plan addresses as `resources`. A quarantined test's skip reason (pytest) or the `// quarantine:` comment above its `test.skip` (bun) reads `quarantine: <issue URL> -- <why> (expires YYYY-MM-DD)`.
  *Why:* an exception without a reason and an end date becomes permanent. [tool: suppression guard in `check`; Betterleaks' inline `betterleaks:allow` takes the same tail, review]
- Trivy is installed as a pinned binary through mise, never through `trivy-action`.
  *Why:* `trivy-action` tags were hijacked (CVE-2026-33634). [review]

## Testing

- A gate counts only once a planted-violation fixture proves it fails and names the rule.
  *Why:* a gate that can't fail is decoration. [tool: `repo-checks` planted-violation suite]
- Unmarked tests are `unit` (1 s, loopback only); any other test carries exactly one of `integration`, `cloud`, `eval`. The root `mise run test` runs every package's `unit` + `integration` tests and `//infra:test`; `mise run test:cloud` runs the `cloud` tier.
  *Why:* tasks select tiers by marker, so a test's tier must be unambiguous. [tool: root `conftest.py`, `--strict-markers`]
- Per-test timeouts: `unit` 1 s, or 30 s when it uses the moto server fixture (importing moto and building botocore clients takes seconds under a parallel `check`); `integration` 60 s, `cloud` 300 s, `eval` 900 s. A test that needs more sets `pytest.mark.timeout(n)` with a comment saying why; an explicit timeout wins over its tier's.
  *Why:* a hung test fails fast, and every slow one is visible. [tool: root `conftest.py`, `pytest-timeout`]
- Outside `cloud`, tests see only dummy AWS credentials and a local endpoint; adapter tests use the `moto` fixture, never `mock_aws` patching.
  *Why:* a unit test must never reach real AWS. [tool: root `conftest.py` credential guard]
- `domain` + `application` keep ≥ 95 % branch coverage per package at `unit`.
  *Why:* the functional core is where behaviour lives. [tool: `mise run :coverage`]
- Tool rules without a fixture of their own: the import-linter contracts "Sibling modules form no cycles", "capstone_platform never imports contracts", "Deployable entrypoints sit above their core", "Tooling packages are independent", "Contexts and deployables never import tooling", "claimgen never imports contracts" and `unmatched_ignore_imports_alerting` share the gate ten import-linter fixtures prove; tflint's naming and typed-variable rules share the tflint fixture; Ruff `TID251` (mock, Powertools tracing), `PGH` and `RUF100` share the Ruff fixtures; the uv/mise `config_roots` glob, `[monorepo.task_defaults]`, bunfig `exact`/`minimumReleaseAge`, `check-added-large-files`, `tofu init -lockfile=readonly` and `gh actions-lock --verify` would need a network registry, a second repo layout or CI to plant. `//infra:validate-iam` needs real AWS, so it is not in `check`; instead it self-tests on every run against its own planted policy (`infra/policies/planted/`) and fails if that isn't blocked.
  *Why:* a fixture per rule is the goal; where one would only re-prove the same tool run, or needs the network, we say so instead of claiming it. [review]

## Contracts

- Every event model is listed in `contracts.EVENT_SCHEMAS`, and its validation-mode JSON Schema equals its serialization-mode one.
  *Why:* the registry is what `gen` exports, and types like `Decimal` export differently per mode, so the schema would lie. [tool: contracts test `test_validation_schema_equals_serialization_schema`]
- Every generated artefact is committed and has a mise `gen` task; never hand-edit one.
  *Why:* reviewers and consumers read the committed file, so it must match its source. [tool: `//:gen-check`, run from the `contracts` and `api-client` `check`s: it hashes every file under `GEN_PATHS`, runs `mise run gen` (Pydantic event schemas, then Orval's Zod clients once the OpenAPI document exists) and fails if any hash changed, which also catches an uncommitted hand edit]
- Within a version, event schema changes are additive only (new optional fields).
  *Why:* context stacks deploy independently, so a removed or narrowed field breaks a consumer silently. [tool: `//:compat-check` (oasdiff `--fail-on WARN` vs the merge-base), CI only]

## Cost

- The `bootstrap` stack keeps a monthly AWS Budget ($30) that emails at 50 % and 80 % actual and 100 % forecast, a Cost Anomaly Detection subscription by service, and at 100 % actual triggers `cost-guard`, which denies every project role except the deploy roles and itself.
  *Why:* a learning account has no other spend control, and budget data lags by hours, so the cap acts on its own. [tool: `bootstrap` `tofu test` `spending_cap`]

## Review-only rules

Rules no tool can check, grouped by area. `/code-review` holds every change to them. Tool-enforced rules stay in the sections above and are not repeated here.

### Structure and modules

- No `async def` in `domain`.
  *Why:* the domain is a pure functional core, and async there means I/O has leaked in. [review]
- `capstone_platform` holds no domain terms (Claim, Policy, Adjuster, Region and so on).
  *Why:* a domain term in `platform` is the start of a shared kernel. [review]
- Split by concept, not by size: a module holds one concept behind one interface, and a file over ~400 lines must justify itself.
  *Why:* a hard length cap pushes shallow splits, and the complexity rules already bound functions. [review]
- Every package's `__init__.py` lists its interface in an explicit `__all__`.
  *Why:* import-linter blocks private imports, but only `__all__` says which public names are the interface. [review]
- Docstrings on public interfaces say *what* and *why*, never the types; ports document their contract, including the errors they raise.
  *Why:* the types are already in the signature, and callers need the contract. [review]

### Python: async

- `asyncio.to_thread` appears only in `adapters/` and `capstone_platform`.
  *Why:* blocking I/O is wrapped once, at the edge. [review]
- Every fan-out uses `asyncio.TaskGroup` (never bare `gather`) and is bounded by an `asyncio.Semaphore` inside the adapter.
  *Why:* unbounded fan-out exhausts the thread pool and the connection pool. [review]
- botocore `connect_timeout`, `read_timeout` and `retries` are the real deadlines; `asyncio.timeout` is only a backstop.
  *Why:* cancelling a task doesn't stop its thread. [review]
- No `boto3.resource` and no `boto3.client()` on the default session: one `Session` per process, with clients built once in `compose`.
  *Why:* the default session isn't safe to share across threads, and per-call clients cost time. [review]
- Semaphores, locks and other loop-bound primitives are created per invocation or lazily on the runner's loop, never at module scope.
  *Why:* a primitive bound to a dead loop fails on the next invocation. [review]
- Adapter semaphore ≤ executor workers ≤ botocore `max_pool_connections`, all derived from one setting.
  *Why:* any mismatch turns into queueing or pool-full warnings under load. [review]
- Lambda handlers are sync and drive async code through a module-level `asyncio.Runner` from `capstone_platform`.
  *Why:* the loop and its clients survive across warm invocations. [review]

### Python: models, errors and composition

- `domain` and `application` types are `@dataclass(frozen=True, slots=True, kw_only=True)`; exceptions are the one exception (see leaf errors below).
  *Why:* immutable, cheap and unambiguous at the call site. [review]
- Use cases take a command dataclass and return a result dataclass; conversion happens only in entrypoints (model → command) and adapters (wire ↔ domain).
  *Why:* the core never sees wire shapes. [review]
- Inbound Pydantic models we own use `ConfigDict(frozen=True, extra="forbid")`; models of AWS events we consume use `extra="ignore"`.
  *Why:* reject junk in what we control, and tolerate AWS adding fields. [review]
- Expected business outcomes (denied, needs review, Guardrail intervened, model abstained) are return values, never exceptions; no Result library.
  *Why:* exceptions are for failures, and outcomes are part of the use case's contract (`docs/adr/0003-per-context-error-categories-and-category-named-step-functions-errors.md`). [review]
- Each context has its own `<Context>Error` category hierarchy; every leaf subclasses exactly one category, leaves never subclass leaves, and a bare category is never raised.
  *Why:* callers react to six stable categories, not to leaf names (ADR 0003). [review]
- Classify by meaning to the caller: a dependency's correct "no" maps to its category (`NoSuchKey` → a `NotFound` leaf), and only a failing dependency becomes an `UpstreamError` leaf carrying `dependency` and `raise ... from exc`.
  *Why:* a missing document is not an outage, and retries must target only real outages. [review]
- Domain errors live in their concept module, port errors live next to their `Protocol`, and raw botocore exceptions never reach `application`.
  *Why:* errors are part of an interface, and botocore is an adapter detail. [review]
- No error wrapping module → module inside a context; `capstone_platform` raises only its own technical errors, which adapters translate; errors never cross contexts.
  *Why:* each boundary translates once, and contexts talk only through events. [review]
- `except Exception` appears only in entrypoints, which map categories to HTTP codes (422/404/409/403/503/502, else 500) with a stable `code` and never echo exception text in a 5xx.
  *Why:* one mapping point, and internals never leak to clients. [review]
- Step Functions task Lambdas re-raise through the `capstone_platform` helper as category-named errors, with the leaf name in `Cause`.
  *Why:* state machines `Retry`/`Catch` on stable names (ADR 0003). [review]
- Strands `@tool`s catch the context base error and return a structured result (`Forbidden` is never retried by rephrasing); unexpected exceptions propagate.
  *Why:* the model can recover from expected failures but must not paper over bugs. [review]
- Errors, in every layer, are `@dataclass(kw_only=True)` exceptions (never frozen or slotted) with typed fields; a leaf's message is built from those fields and carries IDs only.
  *Why:* messages end up in logs, which must hold no PII or document content; `contextlib` and `asyncio` assign `__traceback__`, which a frozen dataclass refuses. [review]
- Each deployable has one hand-written `compose(settings) -> UseCases` in `entrypoints`, run once per cold start; no DI container.
  *Why:* wiring stays explicit, greppable and testable. [review]
- A use case is a frozen dataclass whose fields are its ports, with `async def __call__(cmd)`.
  *Why:* tests build it directly from the fakes. [review]
- Each deployable has one `pydantic-settings` `Settings` class, read only in the entrypoint and passed to `compose`.
  *Why:* config is parsed and validated once, at the edge. [review]
- Ports are `typing.Protocol`, never ABCs; use PEP 695 `type` aliases and generics; type boto3 clients with `types-boto3`.
  *Why:* structural typing keeps fakes free of inheritance, and the modern syntax is the 3.14 default. [review]
- No `from __future__ import annotations`.
  *Why:* PEP 649 deferred annotations are the default in 3.14. [review]

### Python: logging, tracing, IDs and time

- The domain never logs; `application` and `adapters` use stdlib `logging.getLogger(__name__)`; only entrypoints configure Powertools Logger.
  *Why:* `application` needn't import `capstone_platform`, and one place owns the log config. [review]
- Tracing uses `opentelemetry-api` only, with spans created in `capstone_platform` and adapters.
  *Why:* one trace model end to end (`docs/adr/0002-opentelemetry-over-x-ray-sdk-and-powertools-tracer.md`). [review]
- Entity IDs are UUIDv7 (`uuid.uuid7()`) from the `IdGenerator` port, typed as a `NewType` over `UUID` (e.g. `ClaimId`).
  *Why:* time-ordered IDs index well, and `NewType` stops a `PolicyId` passing as a `ClaimId`. [review]
- `Clock` and `IdGenerator` are `application` ports; the domain receives `now` and new IDs as plain arguments.
  *Why:* the domain stays deterministic and trivially testable. [review]
- `Clock` returns UTC, and datetimes serialise as ISO 8601 with `Z`.
  *Why:* one time zone on the wire removes a whole class of bugs. [review]
- Value objects validate in `__post_init__` and raise `InvalidInput` leaves.
  *Why:* an invalid value object can't exist. [review]
- Where redelivery is possible, Powertools Idempotency wraps the sync handler, and every mutating adapter call is idempotent by design (provisional until the first redeliverable entrypoint).
  *Why:* S3, EventBridge and Step Functions all deliver at least once. [review]

### TypeScript

- TanStack Query is the one cache for server data; no global store unless a real need appears.
  *Why:* most "global state" here is server data, which Query already owns. [review]
- API responses are parsed with the generated Zod schemas in the `api` layer, never cast.
  *Why:* TypeScript types vanish at runtime; only parsing proves the server sent what we think. [review]
- Forms, runtime config and route search params are validated with Zod 4, and `z.config({ jitless: true })` runs at startup.
  *Why:* every input is checked, and Zod's JIT probe would trip the strict CSP. [review]
- The `api` layer maps HTTP errors into a typed union with the six error categories as `kind`; business outcomes stay return values; each route has an error boundary.
  *Why:* the UI handles failures by category, and one route crashing doesn't blank the app. [review]
- Runtime config comes only from `/config.json`, parsed with Zod at startup, and holds public identifiers only.
  *Why:* one build artefact deploys to every environment, with values flowing from OpenTofu. [review]
- Model output renders only through `@/shared/model-output`, as sanitised markdown (`react-markdown` without `rehype-raw`, so raw HTML stays text).
  *Why:* model output is untrusted and may carry injected HTML; one renderer means one place to get it right. [review]
- Rendered model output has images disabled, `https:`-only links with `rel="noopener noreferrer"` and `target="_blank"`, and code blocks as plain text.
  *Why:* a prompt-injected image URL leaks data the moment it renders. [review]
- Every model-output renderer has a hostile-output component test (script tags, `javascript:` links, image beacons).
  *Why:* the sanitising is tested, not assumed. [review]
- Auth tokens live in an in-memory `KeyValueStorage` (or Amplify cookie storage), never in `localStorage`.
  *Why:* tokens never touch persistent JS-readable storage. [review]
- The build emits no inline scripts or styles, and every new UI dependency is checked for injected `<style>` tags or `eval`.
  *Why:* the strict CSP forbids both. [review]

### Security

- Synthetic data is treated as real: PII is any Claimant identifier (name, address, phone, email, policy number, bank details, date of birth) plus staff name and email; all document content is sensitive.
  *Why:* habits formed on fake data carry over to real data. [review]
- Log `extra`, span attributes, error messages and metric dimensions carry only IDs, enums, numbers, durations, status codes and dependency names.
  *Why:* an allowlist can't leak free text, document content, prompts or completions. [review]
- The Powertools Logger has a redacting formatter; GenAI content capture is off in OTel, Strands and AgentCore; Bedrock model-invocation logging is off.
  *Why:* backstops for the allowlist, because prompts and completions hold document content. [review]
- CloudWatch log groups have a fixed 30-day retention; `python-lambda` takes no retention input.
  *Why:* bounded exposure and bounded cost. [review; `python-lambda` `tofu test`]
- One IAM role per Lambda, agent and state machine, defined in the concept module that owns the resource.
  *Why:* least privilege per principal, reviewed next to what it grants. [review]
- IAM policies are written only as `aws_iam_policy_document`, with no AWS managed policies and logs access scoped to the function's own log group.
  *Why:* managed policies grant far more than we need. [review]
- No `*` in IAM actions, except in `Deny` statements (a broader deny is safer) and in KMS key policies, where the key's own account-root statement takes `kms:*`; a `*` resource only where the service supports nothing narrower, with a comment saying why.
  *Why:* wildcards hide privilege growth. [review]
- Every `iam:PassRole` is constrained by `iam:PassedToService`; no permission boundaries.
  *Why:* `PassRole` is a privilege-escalation path. [review]
- Secrets live in SSM `SecureString` (Secrets Manager only for the RDS-managed Aurora secret) and never in a `.tf` file, variable default or output.
  *Why:* state files and plans are readable, and SSM standard tier costs $0. [review]
- Secrets are fetched at cold start through Powertools Parameters, never from environment variables; no `.env` files.
  *Why:* environment variables show up in consoles, logs and crash dumps. [review]
- Locally, secrets come from fnox (`fnox.toml`): the `plain` profile holds Floci-tier dummies, and `MISE_ENV=dev` switches to `aws-ps` (the dev account's SSM Parameter Store). Only mise tasks that declare `secrets = [...]` receive them; `mise exec` and `mise env` never expose them.
  *Why:* a secret reaches only the task that needs it, and no value sits in a file or a shell export. [review]
- Every boundary validates: API Gateway request validator and body-size limit, Pydantic `extra="forbid"`, presigned POST size and content-type conditions, magic bytes and page count before BDA, consumed events in the anti-corruption adapter.
  *Why:* each boundary trusts nothing from the one before. [review]
- Document-derived text goes to models as delimited data, never as instructions, and model output is parsed into a schema before anything acts on it.
  *Why:* documents are attacker-controlled (indirect prompt injection). [review]
- Text-to-SQL output runs only under user-scoped Lake Formation credentials.
  *Why:* generated SQL is untrusted, so the credentials, not the prompt, limit what it reads. [review]
- Every model call carrying user input or document-derived text goes through a Guardrail whose ID and version are settings with no default; an unguarded call carries a comment saying why.
  *Why:* see `docs/adr/0004-guardrails-on-document-derived-text-with-a-switch.md`. [review]
- Only the document-derived call site's `guardrail` switch can be `off`; "off" is an explicit value, and each bypassed call emits `guardrail_bypassed`.
  *Why:* user input is always guarded, and a bypass is always visible (ADR 0004). [review]
- Encryption uses AWS-managed or AWS-owned keys unless a service or decision requires a customer-managed key. Current ones: the budget alert topic's key (AWS Budgets can't publish to a topic encrypted with `aws/sns`) and the state bucket's key.
  *Why:* customer-managed keys cost money and add key-policy surface. [review]
- No VPC for Lambdas or agents; Aurora has no public endpoint and is reached only through the Data API.
  *Why:* a NAT Gateway breaks the budget (`docs/adr/0005-no-vpc-aurora-through-the-data-api-only.md`). [review]

### Testing

- Tests are written test-first with the `tdd` skill, in vertical slices starting from a use-case test on fakes, and ship in the slice's PR.
  *Why:* tests written afterwards test the implementation, not the behaviour. [review]
- Trophy shape: most tests are use-case tests built from in-memory fakes; direct domain tests only where logic is dense; entrypoint tests only check mapping.
  *Why:* use-case tests survive refactoring and still run the real domain. [review]
- Fakes over mocks: an allowlisted `unittest.mock`, botocore `Stubber` or `mock.module` use carries an inline justification and only covers a third-party edge no fake can.
  *Why:* mocks assert on calls, fakes on behaviour. [review]
- Every test has a one- or two-line docstring saying what it is *for* (the behaviour or risk it guards), never its name reworded.
  *Why:* the name says what happens; the docstring says why a reader should care if it fails. [review]
- Each port has one abstract contract suite, covering its error categories, parametrised over the in-memory fake and the real adapter.
  *Why:* it proves the fake behaves like the real thing. [review]
- Test data comes from each context's `builders` module of plain functions with valid defaults and keyword overrides; no factory_boy or polyfactory.
  *Why:* builders read as domain language and return real frozen dataclasses. [review]
- Hypothesis covers value-object validation, domain invariants and wire round-trips; it is not the default for use-case tests.
  *Why:* property tests pay off where the input space is wide. [review]
- A test name is a sentence about behaviour in glossary terms (`test_claim_over_authority_limit_needs_review`); a new term means a glossary update in the same PR.
  *Why:* tests document the domain in its own language. [review]
- One test file per behaviour area; test classes only for contract suites.
  *Why:* behaviour, not class structure, organises tests. [review]
- Every `# pragma: no cover` carries an inline why.
  *Why:* the coverage gate is honest only if its exclusions are justified. [review]
- No automatic retries: a flaky test is fixed, or quarantined (format under Security).
  *Why:* retries hide real races. [review]
- No session-scoped async fixtures; shared expensive resources (Floci, the moto server) are sync fixtures.
  *Why:* test loops are function-scoped, so a session-scoped async fixture would cross loops. [review]
- `cloud` tests assert structure and contract, never generated content, and use the cheapest model or configuration that exercises the path.
  *Why:* quality belongs to evals, and `cloud` runs cost money. [review]
- Frontend tests inject an in-memory fake `api` (e.g. `createFakeClaimsApi`) through the feature's provider, rendered with `web/test/render.tsx`; no MSW.
  *Why:* the same fake backs component tests, faked Playwright journeys and demo mode. [review]

### Contracts and events

- `contracts` holds only cross-context events, one module per event, with the version in the class name (`ClaimSettledV1`).
  *Why:* API models aren't published language, and the class name makes the version explicit. [review]
- EventBridge `detail-type` stays stable, and `detail.schema_version` is a `Literal[N]` const.
  *Why:* rules can match on the version once a v2 exists, without renaming the event. [review]
- A breaking event change adds a new version class and schema file, and the producer dual-publishes until every consumer has moved; the PR deleting the old version names them.
  *Why:* context stacks deploy independently. [review]
- Contract models use `extra="ignore"`, never `"forbid"`.
  *Why:* consumers are tolerant readers, so an older consumer must accept a newer producer's added field. [review]
- Contract and API fields are JSON-native only, and money is integer cents in fields named `*_cents`, never `Decimal` or `float`.
  *Why:* `Decimal` constraints vanish from the exported schema, and floats round. [review]
- API changes follow expand → migrate → contract: add, deploy, move the frontend, then remove in a later PR.
  *Why:* the SPA is the only client, so there's no URL versioning. [review]

### Cost

- Every Bedrock call sets `maxTokens`.
  *Why:* an unbounded completion is an unbounded bill. [review]
- Every agent has a cap on iterations or tool calls.
  *Why:* a looping agent burns tokens until something stops it. [review]
- Every Step Functions loop or `Map` state is bounded.
  *Why:* budget data lags by hours, so the code must bound itself. [review]
- Every eval run has a case cap.
  *Why:* evals call real models, so a run's cost must be known up front. [review]

### Named fallbacks

What we switch to if a pick fails us. These are listed here, never configured.

- ty → Pyrefly; Oxlint and Oxfmt → Biome; Betterleaks → Gitleaks; `uv audit` → pip-audit; tflint-ruleset-opa direction rules → an allowlist script over `source =` lines.
  *Why:* each pick is young (ty, Oxfmt, Betterleaks, `uv audit`) or experimental (the OPA ruleset); the fallback is the mature tool, or the plain script, it replaced.
- happy-dom → vitest browser mode; Zod → Valibot; fnox → a mise task running `aws ssm get-parameter --with-decryption`.
  *Why:* happy-dom may miss a browser behaviour a test needs; Valibot only if Zod's bundle size hurts; fnox is the newest link in the secrets path.
