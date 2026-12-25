# Coding standards

The rules every change is held to. `/code-review` and implementing agents read this file, then the area file for every area a change touches.

## Areas

- [Backend](./backend/CODING_STANDARDS.md): Python packages, import boundaries, Python tests, contracts and events, model-call cost caps
- [Frontend](./frontend/CODING_STANDARDS.md): TypeScript, the SPA's import boundaries, model-output rendering and the CSP
- [Infra](./infra/CODING_STANDARDS.md): OpenTofu stacks and modules, IAM, encryption, the spending cap

This file holds the rules that span every area.

## Rule format

Every rule is one bullet:

```md
- **`slug-id`** · The rule, in one line.
  - *Why:* one line of why.
  - *Enforced:* <gate> · fixture `planted/<name>`   (or: review)
```

- The ID is kebab-case and unique across all four standards files; `/code-review` and gate output cite rules by it, and an ADR's `## Rules` lists IDs instead of restating them.
- *Enforced* names the gate when a tool fails `mise run check` on a broken rule, and each planted-violation fixture under `backend/tooling/repo-checks/planted/` that proves it; `gates-without-fixtures` lists the tool rules that have none of their own, and why. `review` means tools can't check it and `/code-review` does.
- Review-only rules sit last in each file, under "Review-only rules". Named fallback tools (what to switch to if a pick fails us) are listed once, under `fallbacks-listed-not-configured`, never configured.

## Rules

- **`standards-format`** · Every rule in a `CODING_STANDARDS.md` follows the rule format above, with an ID unique across the repo, a *Why* line and an *Enforced* line whose fixtures exist.
  - *Why:* a rule cited by ID must resolve to exactly one rule, and a fixture that doesn't exist proves nothing.
  - *Enforced:* `//:check-standards` in `check` and prek · fixture `planted/standards-duplicate-id` · fixture `planted/standards-missing-why` · fixture `planted/standards-missing-enforced` · fixture `planted/standards-unknown-fixture` · fixture `planted/standards-malformed-rule`

- **`adr-format`** · Every ADR follows `.agents/skills/domain-modeling/ADR-FORMAT.md`: a header with `name` (the filename slug), `description`, `type`, `kind` and `scope` globs that each match a path; it sits in `docs/adr/` or, for `type: context`, in `docs/contexts/<context>/adr/`; it has the sections its `kind` requires; and its `## Rules` lists only rule IDs these files define.
  - *Why:* `/code-review` finds ADRs by `scope` and enforces their rules by ID, so a broken header or a dangling ID silently drops a decision from review.
  - *Enforced:* `//:check-adrs` in `check` and prek · fixture `planted/adr-missing-header` · fixture `planted/adr-name-mismatch` · fixture `planted/adr-bad-type` · fixture `planted/adr-bad-kind` · fixture `planted/adr-scope-unmatched` · fixture `planted/adr-wrong-folder` · fixture `planted/adr-missing-section` · fixture `planted/adr-unknown-rule`

## Structure

- **`shared-task-names`** · Every package answers to the shared task names `fmt`, `lint`, `typecheck`, `test`, `build`, `check`; a package's `mise.toml` only lists the tasks that apply to it.
  - *Why:* `mise run --affected //...:<task>` works the same everywhere.
  - *Enforced:* `[monorepo.task_defaults]` (no fixture: see `gates-without-fixtures`)
- **`root-gates`** · Repo-wide gates sit in the root `mise.toml`: `lint-root` (Ruff and ty over root-level files such as `conftest.py`, which no package covers) and `root-config`, a no-op every project `check` depends on, so a root-file change re-runs every `check` under `--affected`.
  - *Why:* root files sit outside every package, and mise's `--affected` doesn't fan a root change out on its own.
  - *Enforced:* `lint-root` in `check` · fixture `planted/ruff-root-file-unused-import`; `root-config`: review
- **`tools-pinned`** · Every tool is pinned to an exact version: binaries in `mise.toml`; Ruff and ty in the root uv `dev` group (`uv.lock`), run through `uv run`, and bumped together by one Dependabot group.
  - *Why:* local machines, CI and the editor run the same versions, and a Ruff bump that changes a rule lands with the ty bump it was tested with.
  - *Enforced:* review
- **`generated-artefacts-committed`** · Every generated artefact is committed and has a mise `gen` task; never hand-edit one.
  - *Why:* reviewers and consumers read the committed file, so it must match its source.
  - *Enforced:* `//:gen-check`, run from the `contracts`, `claims-handling/core`, `claims-handling/api` and `api-client` `check`s: it hashes every file under `GEN_PATHS`, runs `mise run gen` (Pydantic event schemas, the OpenAPI document and the Bedrock Data Automation blueprint, then Orval's Zod client) and fails if any hash changed, which also catches an uncommitted hand edit · fixtures `planted/gen-check-hand-edited-schema`, `planted/gen-check-stale-blueprint`
- **`versions-in-sync`** · One version for the whole repo: the root `VERSION` file (plain `MAJOR.MINOR.PATCH`) is the source of truth, every `backend/*/*/pyproject.toml` and `frontend/*/package.json` copies it, and only `mise run release` changes it. A new package starts at the current version, not `0.0.0`.
  - *Why:* nothing is published and the deployables ship together, so per-package versions would only add bookkeeping, and a drifted one reports the wrong release in telemetry (#75).
  - *Enforced:* `//:check-versions` in `check` and prek · fixture `planted/versions-manifest-drift` · fixture `planted/versions-invalid-semver`
- **`onboarding-docs-in-sync`** · The root `README.md` (the front door) and `DEVS.md` (human onboarding) stay true to the repo: DEVS.md names every workflow, every `mise run <task>` in either resolves, relative links resolve, and README's file tree lists only real paths and every top-level folder. Neither copies tool versions; they point at `mise.toml`.
  - *Why:* both files are mostly pointers, and a pointer goes stale silently when what it points at moves.
  - *Enforced:* `//:check-onboarding-docs` in `check` and prek · fixture `planted/onboarding-docs-workflow-unlisted` · fixture `planted/onboarding-docs-unknown-task` · fixture `planted/onboarding-docs-broken-link` · fixture `planted/onboarding-docs-tree-missing-path` · fixture `planted/onboarding-docs-tree-unlisted-dir`; no copied versions: review

## Security

- **`no-committed-secrets`** · No secret is ever committed; Betterleaks fails on any finding, at any confidence.
  - *Why:* the repo is public, so a committed secret is exposed at once, and there is no GHAS push protection behind us (#32).
  - *Enforced:* Betterleaks in `check` (`//:scan-secrets`) and prek; full history in CI · fixture `planted/betterleaks-fake-secret` · fixture `planted/betterleaks-bundled-secret`
- **`no-keys-or-large-files`** · No private key and no file over 500 KiB is committed, unless `.gitattributes` puts that exact file in Git LFS (the golden set's PDFs, for one).
  - *Why:* obvious mistakes are cheapest to stop before the commit exists.
  - *Enforced:* prek builtins `detect-private-key`, `check-added-large-files` · fixture `planted/private-key`
- **`zizmor-clean`** · GitHub workflows pass zizmor offline; medium severity and up fails.
  - *Why:* workflows run with repo credentials, so injection and over-broad permissions are real paths in.
  - *Enforced:* zizmor `--offline` in `check` (`//:zizmor`) and prek; online in CI · fixture `planted/zizmor-template-injection`
- **`actions-locked`** · Every action is pinned in `.github/workflows/actions.lock`; rerun `gh actions-lock` after changing any `uses:`.
  - *Why:* tags are mutable; the lockfile pins direct and transitive actions to commits (#26).
  - *Enforced:* `gh actions-lock --verify` in CI (no fixture: see `gates-without-fixtures`)
- **`workflow-aws-outside-environment`** · No workflow holds AWS keys; only a job in a `dev-*` environment may mint an OIDC token or assume a role. A role assumed inside a local composite action counts as the calling job's.
  - *Why:* PR CI runs branch code, and the CI roles trust only `environment:` subjects (#29, #54).
  - *Enforced:* workflow guard in `repo-checks`, which follows `./` and `$/` actions · fixture `planted/workflow-aws-outside-environment`
- **`no-local-actions`** · No local actions (`.github/actions/`) while the repo has directory symlinks: shared workflow steps are repeated, each copy pointing at the other.
  - *Why:* the runner can't stage a `$/` action from a repo with a directory symlink (`.claude/skills`); `./` actions escape `actions.lock`.
  - *Enforced:* review
- **`pr-workflows-skip-drafts`** · PR workflows run on `opened, synchronize, reopened, ready_for_review`, and every job carries `if: !github.event.pull_request.draft`.
  - *Why:* a draft is work in progress; CI minutes and the AWS plan wait until it's marked ready. A skipped required check passes, but a draft can't merge.
  - *Enforced:* review
- **`workflow-apply-off-main`** · Only a workflow triggered solely by pushes to `main` may use environment `dev-apply`, and `dev-apply` accepts deployments from `main` only.
  - *Why:* the apply role trusts the `dev-apply` subject alone, so PR code must never reach it (#61).
  - *Enforced:* workflow guard `workflow-apply-off-main`; branch rule: set by `//infra:bootstrap:dev` · fixture `planted/workflow-apply-off-main`
- **`ci-skips-nfip-data`** · No workflow downloads the NFIP file or loads it, or pulls all of Git LFS: no `lfs: true` checkout, no `git lfs pull` or `fetch` without `--include=<path>`, no `nfip:*` task.
  - *Why:* FEMA can ask us to destroy every copy, so the file stays out of CI's caches and artifacts; a load replaces a table, so a person runs it (#102, #116). Git LFS now holds only the golden set's PDFs, but its bandwidth is metered and no gate reads them, so a job pulls just the ones it needs.
  - *Enforced:* workflow guard `workflow-nfip-data` · fixture `planted/workflow-nfip-data`
- **`release-age-7-days`** · No package version younger than 7 days is installed: uv `exclude-newer = "7 days"`, bun `minimumReleaseAge`, Dependabot cooldown, all aligned.
  - *Why:* most malicious releases are caught and yanked within days.
  - *Enforced:* uv `exclude-newer` (planted-index test `test_release_age` in `repo-checks`)
- **`security-fix-exception`** · A security fix that can't wait gets a per-package exception in `exclude-newer-package`, with a comment naming the advisory.
  - *Why:* the release age must not block a patch for a known vulnerability.
  - *Enforced:* review
- **`uv-malware-check`** · `UV_MALWARE_CHECK=1` stays set in `mise.toml`; it is never bypassed with `UV_MALWARE_CHECK=0`.
  - *Why:* uv checks OSV's malicious-package feed before installing.
  - *Enforced:* review
- **`gate-thresholds`** · Thresholds: secrets, any finding fails. SCA (`uv audit`, `bun audit` in `//:audit`): any advisory fails, at every severity, fixed or not (stricter than #32, since the tools don't report fix and severity together). Trivy config: HIGH/CRITICAL. IAM validator: `ERROR`, `SECURITY_WARNING`. zizmor: medium and up. Ruff `S`: blocking, `S101` allowed in tests only.
  - *Why:* each gate fails on exit code, since there is no SARIF view (#32).
  - *Enforced:* each gate's own flags
- **`exception-tail`** · Every exception uses one tail, `-- <why> (expires YYYY-MM-DD)`, valid through that date: inline `noqa`/`ty: ignore` (Python), `trivy:ignore:<id>` (IaC) and `oxlint-disable*` (TypeScript), each naming its rule. Baseline files (`.trivyignore`, `.gitleaksignore`, `.betterleaksignore`, ...) are banned. An advisory that can't be fixed yet is an `audit-ignores.toml` entry with `id`, `tool`, `reason` and `expires`; an accepted IAM validator finding is one too, with `tool = "iam-validator"`, the finding code as `id` and the exact plan addresses as `resources`. A quarantined test's skip reason (pytest) or the `// quarantine:` comment above its `test.skip` (bun) reads `quarantine: <issue URL> -- <why> (expires YYYY-MM-DD)`.
  - *Why:* an exception without a reason and an end date becomes permanent.
  - *Enforced:* suppression guard in `check`; Betterleaks' inline `betterleaks:allow` takes the same tail, review · fixture `planted/suppression-reasonless` · fixture `planted/suppression-baseline-file` · fixture `planted/suppression-audit-ignore-expired` · fixture `planted/suppression-quarantine-without-issue`
- **`trivy-binary-not-action`** · Trivy is installed as a pinned binary through mise, never through `trivy-action`.
  - *Why:* `trivy-action` tags were hijacked (CVE-2026-33634).
  - *Enforced:* review
- **`pii-definition`** · Synthetic data is treated as real: PII is any Claimant identifier (name, address, phone, email, policy number, bank details, date of birth) plus staff name and email; all document content is sensitive.
  - *Why:* habits formed on fake data carry over to real data.
  - *Enforced:* review
- **`log-allowlist`** · Log `extra`, span attributes, error messages and metric dimensions carry only IDs, enums, numbers, durations, status codes and dependency names.
  - *Why:* an allowlist can't leak free text, document content, prompts or completions.
  - *Enforced:* Python logs: `capstone_platform.configure_logging` drops everything unlisted, tested with planted PII; the rest: review
- **`local-secrets-fnox`** · Locally, secrets come from fnox (`fnox.toml`): the `plain` profile holds Floci-tier dummies, and `MISE_ENV=dev` switches to `aws-ps` (the dev account's SSM Parameter Store). Only mise tasks that declare `secrets = [...]` receive them; `mise exec` and `mise env` never expose them.
  - *Why:* a secret reaches only the task that needs it, and no value sits in a file or a shell export.
  - *Enforced:* review

## Testing

- **`gate-needs-planted-fixture`** · A gate counts only once a planted-violation fixture proves it fails and names the rule.
  - *Why:* a gate that can't fail is decoration.
  - *Enforced:* `repo-checks` planted-violation suite
- **`gates-without-fixtures`** · Tool rules without a fixture of their own: the import-linter contracts "Sibling modules form no cycles", "capstone_platform never imports contracts", "Deployable entrypoints sit above their core", "Tooling packages are independent", "Contexts and deployables never import tooling", "claimgen never imports contracts" and `unmatched_ignore_imports_alerting` share the gate ten import-linter fixtures prove; tflint's naming and typed-variable rules share the tflint fixture; Ruff `TID251` (mock, Powertools tracing), `PGH` and `RUF100` share the Ruff fixtures; dependency-cruiser's "not-to-unresolvable" shares the dependency-cruiser fixtures; Atlas's destructive-change lint (in `migrations:drift`) would need a signed migration that every later one invalidates; the uv/mise `config_roots` glob, `[monorepo.task_defaults]`, bunfig `exact`/`minimumReleaseAge`, `check-added-large-files`, `tofu init -lockfile=readonly` and `gh actions-lock --verify` would need a network registry, a second repo layout or CI to plant. `//infra:validate-iam` needs real AWS, so it is not in `check`; instead it self-tests on every run against its own planted policy (`infra/policies/planted/`) and fails if that isn't blocked.
  - *Why:* a fixture per rule is the goal; where one would only re-prove the same tool run, or needs the network, we say so instead of claiming it.
  - *Enforced:* review

### Review-only rules

- **`test-first`** · Tests are written test-first with the `tdd` skill, in vertical slices starting from a use-case test on fakes, and ship in the slice's PR.
  - *Why:* tests written afterwards test the implementation, not the behaviour.
  - *Enforced:* review
- **`trophy-shape`** · Trophy shape: most tests are use-case tests built from in-memory fakes; direct domain tests only where logic is dense; entrypoint tests only check mapping.
  - *Why:* use-case tests survive refactoring and still run the real domain.
  - *Enforced:* review
- **`fakes-over-mocks`** · Fakes over mocks: an allowlisted `unittest.mock`, botocore `Stubber` or `mock.module` use carries an inline justification and only covers a third-party edge no fake can.
  - *Why:* mocks assert on calls, fakes on behaviour.
  - *Enforced:* review
- **`test-docstring-says-why`** · Every test has a one- or two-line docstring saying what it is *for* (the behaviour or risk it guards), never its name reworded.
  - *Why:* the name says what happens; the docstring says why a reader should care if it fails.
  - *Enforced:* review
- **`test-names-in-glossary-terms`** · A test name is a sentence about behaviour in glossary terms (`test_claim_over_authority_limit_needs_review`); a new term means a glossary update in the same PR.
  - *Why:* tests document the domain in its own language.
  - *Enforced:* review
- **`no-automatic-retries`** · No automatic retries: a flaky test is fixed, or quarantined (format in `exception-tail`).
  - *Why:* retries hide real races.
  - *Enforced:* review

## Named fallbacks

- **`fallbacks-listed-not-configured`** · What we switch to if a pick fails us, listed here and never configured: ty → Pyrefly; Oxlint and Oxfmt → Biome; Betterleaks → Gitleaks; `uv audit` → pip-audit; tflint-ruleset-opa direction rules → an allowlist script over `source =` lines; happy-dom → vitest browser mode; Zod → Valibot; fnox → a mise task running `aws ssm get-parameter --with-decryption`.
  - *Why:* each pick is young (ty, Oxfmt, Betterleaks, `uv audit`) or experimental (the OPA ruleset), so the fallback is the mature tool, or the plain script, it replaced; happy-dom may miss a browser behaviour a test needs; Valibot only if Zod's bundle size hurts; fnox is the newest link in the secrets path.
  - *Enforced:* review
