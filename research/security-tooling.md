# Modern security tooling for a uv/bun/Terraform monorepo

Research for [#26](https://github.com/hslev/aws-learning-journey/issues/26), child of map [#20](https://github.com/hslev/aws-learning-journey/issues/20). Checked 2026-12-17 against primary sources (project repos, release APIs, official docs).

Constraints: solo developer, ~9 h/week, so tools must be fast, low-noise and well maintained. Repo is **private** and was **created 2026-12-16**, and both facts affect the recommendations below.

## Recommendation at a glance

| Slot | Pick | Where | Runner-up / note |
|---|---|---|---|
| Secret scanning | **Betterleaks v2** (MIT) | prek (staged diff) + CI (full history) | Gitleaks is security-fix-only. TruffleHog is AGPL and network-verifying. |
| Python SCA | **`uv audit --locked`** (preview) | CI (+ scheduled) | pip-audit |
| TS SCA | **`bun audit`** | CI (+ scheduled) | — |
| Cross-ecosystem SCA backstop | **osv-scanner v2** (Apache-2.0) | CI, scheduled | Covers `uv.lock` and `bun.lock` in one pass |
| Python SAST | **ruff `S` rules** (flake8-bandit port) | prek + CI (it's just ruff) | — |
| Python + TS SAST (deeper) | **Opengrep** (LGPL-2.1) | CI only, optional, curated ruleset | Semgrep CE (same engine lineage, rules licence caveat) |
| IaC misconfig | **Trivy `config`** (Apache-2.0), installed pinned via mise | CI | Checkov (Apache-2.0, explicitly lists OpenTofu, slower Python tool) |
| IAM least-privilege | **IAM Access Analyzer via `terraform-iam-policy-validator`** (MIT-0) on the plan JSON | CI, after `plan` (needs OIDC creds) | — |
| GitHub Actions hardening | **zizmor** (MIT) + **workflow lockfile `actions.lock`** + scoped OIDC `sub` | zizmor offline in prek, online in CI, `gh actions-lock --verify` in CI | Manual SHA pinning is redundant once lockfile adopted |
| Cheap hygiene | prek builtins `detect-private-key`, `check-added-large-files` | prek | Rust-native, offline |

## 1. Secret scanning

- **Gitleaks is in maintenance mode.** Its README says it is "feature complete", that future releases will be limited to security fixes, and that the maintainer's focus has moved to Betterleaks ([gitleaks/gitleaks](https://github.com/gitleaks/gitleaks)). Its latest release is v8.30.1 from 2026-03-21 ([releases API](https://api.github.com/repos/gitleaks/gitleaks/releases)).
- **Betterleaks** is the successor from the same author and is MIT-licensed ([betterleaks/betterleaks](https://github.com/betterleaks/betterleaks)). It went **v2.0.0 GA on 2026-12-15**, and v2.0.3 shipped on 2026-12-16 after a long rc series ([releases API](https://api.github.com/repos/betterleaks/betterleaks/releases)).
  - v2 is a breaking release ([v2 migration guide](https://github.com/betterleaks/betterleaks/blob/main/docs/v2_migration.md)):
    - Config is selected explicitly (`--config` / `BETTERLEAKS_CONFIG`), and `.gitleaks.toml` and `.gitleaksignore` are not auto-loaded.
    - Allowlists are replaced by `filter` expressions.
    - `-v` now means *validate*.
    - The SARIF/CSV/JUnit reporters were removed, so only JSON/JSONL remain.
    - Network validation (`--validate`) is **off by default**, which suits offline pre-commit.
    - `gitleaks:allow` comments still work.
  - Implication: on a greenfield repo, start directly on Betterleaks v2. A Gitleaks setup would just need migrating later. Because v2 is days old, pin an exact version.
  - The official `.pre-commit-hooks.yaml` ships the hooks `betterleaks` (golang), `betterleaks-docker` and `betterleaks-system`. Each scans `git diff --cached` via `betterleaks stdin --git-diff --redact` ([file](https://raw.githubusercontent.com/betterleaks/betterleaks/main/.pre-commit-hooks.yaml)).
- **TruffleHog** is AGPL-3.0 since v3, and contributions require a CLA. Its strength is live verification against provider APIs, which is a network call per finding. You can opt out with `--no-verification`. For CI gating it needs `--fail --fail-on-scan-errors` ([trufflesecurity/trufflehog](https://github.com/trufflesecurity/trufflehog)). That's heavier than needed here.
- **GitHub-native secret scanning and push protection** need GitHub Secret Protection on a **private** repo. That's a paid add-on and out of budget, so a local scanner is the primary control.

## 2. Dependency / SCA scanning

- **`uv audit`** was announced on 2026-06-08 ([Astral blog](https://astral.sh/blog/uv-audit)).
  - It is a **preview** feature, meaning unstable with possible breaking changes.
  - It audits the locked resolution against **OSV** and also flags "adverse" statuses such as deprecated projects.
  - Astral calls it a uv-native alternative to pip-audit and claims 4-10x speed, with the caveat that a warm pip-audit cache is comparable.
  - Local `uv 0.12.19 audit --help` confirms these flags: `--locked`, `--frozen`, `--no-dev`/`--only-group`, `--ignore`, `--ignore-until-fixed`, `--output-format text|json|sarif`, `--service-url`, `--script`.
  - **Opt-in malware check:** with `UV_MALWARE_CHECK=1`, `uv sync`/`uv add` abort if a locked package matches an OSV `MAL-` advisory. Astral recommends pairing it with dependency cooldowns ([blog](https://astral.sh/blog/uv-audit)). It's cheap and worth enabling in CI and locally.
- **pip-audit** is still maintained (v2.10.1, 2026-06-10, [releases API](https://api.github.com/repos/pypa/pip-audit/releases)), but it's the legacy path for a uv project.
- **`bun audit`** audits `bun.lock` without `node_modules` against the npm advisory endpoint ([Bun docs](https://bun.com/docs/pm/cli/audit)).
  - Flags: `--audit-level`, `--prod`/`--omit`, `--ignore <GHSA>`, `--json`.
  - Exit code is 1 on remaining vulnerabilities, but also 1 on registry failure, so a network blip fails CI.
  - Filters are CLI-only, so put them in a `package.json` script.
- **osv-scanner v2** is Apache-2.0, released v2.8.0 on 2026-12-17, and is actively maintained ([repo](https://github.com/google/osv-scanner), [releases API](https://api.github.com/repos/google/osv-scanner/releases)).
  - It supports **`uv.lock`** and **`bun.lock`** explicitly ([supported lockfiles](https://google.github.io/osv-scanner/supported-languages-and-lockfiles/)).
  - One tool over the whole monorepo makes it a good **scheduled** backstop, since new CVEs land without a commit.
  - Guided remediation is npm/Maven only, so it's not relevant here.
- **Dependabot** alerts and version updates are free on private repos. Configure a `cooldown`; zizmor even audits for its absence (`dependabot-cooldown`, [zizmor audits](https://docs.zizmor.sh/audits/)).

## 3. SAST (Python and TypeScript)

- **ruff `S` rules** port flake8-bandit, with 71 active rules ([ruff rules](https://docs.astral.sh/ruff/rules/#flake8-bandit-s)). Ruff already runs in prek and CI, so enabling `S` costs nothing extra. Expect to per-file-ignore `S101` (assert) in tests.
- **Opengrep** is a fork of Semgrep v1.100.0, LGPL-2.1, and compatible with Semgrep rules. It supports Python, TS, TSX and JS ([opengrep/opengrep](https://github.com/opengrep/opengrep)). It is actively released (v2.2.0 on 2026-12-16, [releases API](https://api.github.com/repos/opengrep/opengrep/releases/latest)).
- **Semgrep CE** engine is LGPL-2.1, but the Semgrep-maintained registry rules are under the *Semgrep Rules License v1.0* ("internal business use only") ([Semgrep licensing](https://docs.semgrep.dev/licensing)). That's fine for this personal repo but worth knowing. Opengrep can run the same rules.
- For a solo dev, the TS side has no ruff-equivalent security lint built into Biome/oxlint that I could verify. Opengrep is the cross-language option.
  - Run it in **CI only** with a small curated ruleset to keep noise low.
  - Treat it as optional and add it when the TS/Lambda handler surface exists.

## 4. IaC scanning (Terraform / OpenTofu) and IAM least privilege

- **Trivy** is Apache-2.0 and actively released (v0.77.0 on 2026-12-01, [releases API](https://api.github.com/repos/aquasecurity/trivy/releases)).
  - `trivy config` scans Terraform HCL with variable/module evaluation, and also plan JSON ([Trivy Terraform coverage](https://trivy.dev/latest/docs/coverage/iac/terraform/)).
  - **tfsec is now part of Trivy** ([tfsec/tfsec](https://github.com/tfsec/tfsec)), so tfsec itself is legacy.
  - **Supply-chain caveat:** in March 2026 Trivy was compromised, tracked as CVE-2026-33634 ([advisory GHSA-69fq-xp46-6x23](https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23)).
    - A malicious v0.69.4 was published, and Docker Hub v0.69.5/0.69.6 were affected.
    - 76 of 77 `trivy-action` tags and all `setup-trivy` tags were force-pushed to an infostealer.
    - Even old SHA pins of `trivy-action` were affected, because it pulled `setup-trivy` by a mutable tag.
    - Lesson: install the Trivy **binary pinned to an exact version via mise** (with checksum), not via the wrapper action, and keep it out of jobs that hold deploy credentials.
- **Checkov** is Apache-2.0, maintained by Prisma Cloud, and releases often (3.4.15 on 2026-12-13, [releases API](https://api.github.com/repos/bridgecrewio/checkov/releases)). It lists **OpenTofu** explicitly, scans plan JSON, and also scans GitHub Actions workflows ([repo](https://github.com/bridgecrewio/checkov)). It's a heavier Python tool with a larger policy set. It's the runner-up, and the pick if OpenTofu-specific syntax ever trips Trivy, which the Trivy docs don't mention OpenTofu by name.
- **IAM least privilege:** use [awslabs/terraform-iam-policy-validator](https://github.com/awslabs/terraform-iam-policy-validator) (MIT-0) on `terraform show -json` plan output. It wraps IAM Access Analyzer:
  - `validate` runs the policy grammar and best-practice findings.
  - `check-no-new-access` diffs each policy against a reference policy.
  - `check-access-not-granted` asserts that listed actions or ARNs (e.g. `iam:*`, `s3:DeleteBucket`) are never granted.
  - `check-no-public-access` covers resource policies and trust policies.
  - Caveats:
    - Custom policy checks are charged per check.
    - It doesn't see computed policies (e.g. a `jsonencode` that references another resource's ID that is unknown at plan time).
    - It needs AWS credentials, so it runs in CI after `plan` with the OIDC plan role.

## 5. GitHub Actions hardening

- **zizmor** is MIT and at v1.33.1 (2026-11-22, [releases API](https://api.github.com/repos/zizmorcore/zizmor/releases/latest)). It has 43 audits ([zizmor audits](https://docs.zizmor.sh/audits/)), including:
  - `template-injection`, `excessive-permissions`, `unpinned-uses`
  - `impostor-commit`, `known-vulnerable-actions`, `artipacked`
  - `dangerous-triggers`, `secrets-outside-env`, `dependabot-cooldown`
  - Integration ([docs](https://docs.zizmor.sh/integrations/)):
    - The pre-commit hook id `zizmor` is documented to work with prek.
    - Without `GH_TOKEN` it runs **offline audits only**, which suits prek. With a token, online audits run in CI.
    - SARIF upload needs a public repo or GHAS. This repo is private, so **gate on exit code** instead.
  - zizmor understands workflow lockfiles: `impostor-commit`, `ref-confusion` and `ref-version-mismatch` are no-ops for locked workflows.
- **Workflow dependency lockfiles** are **GA since 2026-10-28** on Free/Team/Enterprise ([changelog](https://github.blog/changelog/2026-10-28-github-actions-workflow-lockfiles-are-generally-available), [docs](https://docs.github.com/en/actions/concepts/security/workflow-dependency-lockfiles)).
  - `gh actions-lock` (extension `github/gh-actions-lock`) writes `.github/workflows/actions.lock`, pinning every action, **including transitive ones**, to a SHA plus owner/repo IDs.
  - Workflows keep readable tags. Dependabot regenerates lock entries in its PRs, and `gh actions-lock --verify` is a CI staleness check.
  - It is a strict improvement over hand SHA-pinning, and it addresses exactly the Trivy `setup-trivy` transitive-tag failure above.
  - Reusable workflow calls (`jobs.<id>.uses`) are **not** covered and still need a full SHA.
  - Pair it with the repo policies "Require lockfile" and/or "Require actions to be pinned to a full-length commit SHA", which lockfile entries satisfy ([repo Actions settings](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/managing-github-actions-settings-for-a-repository)).
- **OIDC scoping** ([GitHub OIDC in AWS](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws)):
  - Always condition on `aud = sts.amazonaws.com` and a `sub`.
  - Prefer `environment:<name>` subjects plus environment protection rules over `repo:...:*` wildcards.
  - **Repos created after 2026-07-15 use immutable subject claims with IDs**, e.g. `repo:owner@123/repo@456:environment:prod`. This repo was created 2026-12-16, so the IAM trust policy must match that format, not the classic `repo:hslev/aws-learning-journey:...`.
  - Split roles: read-only plan role for PRs, apply role bound to a protected environment.

## Placement: prek vs CI

**prek (every commit; fast, offline, staged files):**
- Betterleaks `betterleaks` hook on the staged diff.
- `ruff check` with `S` enabled (already present for lint).
- zizmor (offline; scoped to `.github/` via `files`).
- Builtins `detect-private-key` and `check-added-large-files`, which run Rust-native via `repo: builtin` ([prek built-in hooks](https://prek.j178.dev/reference/built-in-hooks/)).

**CI (PR + push to main):**
- `betterleaks git` over full history, to catch anything that bypassed hooks.
- `uv audit --locked` and `bun audit --audit-level=high` (via package.json script).
- `UV_MALWARE_CHECK=1` on `uv sync`.
- `trivy config` on IaC (binary pinned via mise; separate job without deploy creds).
- `gh actions-lock --verify` and zizmor with `GH_TOKEN` (online audits).
- After `terraform/tofu plan` (OIDC plan role): `tf-policy-validator validate` + `check-access-not-granted` (+ `check-no-new-access` once reference policies exist).
- Optional later: Opengrep with a curated ruleset.

**CI scheduled (weekly):**
- `osv-scanner` over the whole repo, plus `uv audit` / `bun audit`, so new advisories surface without a commit.

**GitHub settings:**
- Dependabot (with cooldown).
- Require lockfile / SHA-pinning policy.
- Protected environments for apply.

## Open questions surfaced

- `uv audit` is preview and Betterleaks v2 is days old. Accept the churn (pin exact versions; mise manages them), or start on pip-audit/Gitleaks and migrate? The recommendation is to accept: migrating later costs more than pinning now.
- Trivy vs Checkov for OpenTofu: the Trivy docs don't name OpenTofu. Validate with a quick spike once the first `.tf`/`.tofu` files exist. This hinges on the Terraform vs OpenTofu decision.
- Is a paid GitHub Secret Protection / Code Security add-on, or making the repo public, ever on the table? Either would unlock push protection and SARIF code-scanning UI. Without them, everything gates on exit codes.
