# Modern security tooling for a uv/bun/Terraform monorepo

Research for [#26](https://github.com/hslev/aws-learning-journey/issues/26), a child of map [#20](https://github.com/hslev/aws-learning-journey/issues/20). Checked against primary sources on 2026-12-17.

**Question.** Which modern tools cover this repo's security-scanning surface (secrets, dependency/SCA, SAST, IaC + IAM, GitHub Actions), and where does each run: prek or CI? Ranked on speed, licence, maintenance and fit for a solo developer with ~9 h/week.

## Recommendation at a glance

| Slot | Pick | prek (pre-commit) | CI (GitHub Actions) | Licence |
|---|---|---|---|---|
| Secrets | **Betterleaks v2** (Gitleaks successor) | `betterleaks` hook on the staged diff | Full-history `betterleaks git` scan on PR | MIT |
| Python SCA | **`uv audit`** (preview) | No: needs the network | `uv audit --locked` | Apache-2.0/MIT (uv) |
| TS SCA | **`bun audit`** | No: needs the network | `bun audit --audit-level=high` | MIT (Bun) |
| SCA, one tool for both (alternative) | OSV-Scanner v2 | No | `osv-scanner scan -r .` | Apache-2.0 |
| Install-time malware | `UV_MALWARE_CHECK=1`; Bun `[install.security]` scanner | Runs during install, not as a hook | Same | n/a |
| Python SAST | **Ruff `S` (flake8-bandit) rules** | Already in the Ruff hook | Already in `ruff check` | MIT |
| TS (+ cross-language) SAST | **Opengrep** (optional) | No: too slow for every commit | `opengrep scan` on PR | LGPL-2.1 |
| IaC misconfiguration | **Trivy `trivy config`** (pinned binary, never `trivy-action`) | Optional, on `*.tf` changes | Yes | Apache-2.0 |
| IAM least privilege | **IAM Access Analyzer** via `aws-actions/terraform-aws-iam-policy-validator` | No: needs AWS creds and a plan | On the plan JSON, in the OIDC job | MIT-0 |
| GitHub Actions hardening | **zizmor** + **GitHub workflow lockfile** (`actions.lock`) + SHA-pin policy | `zizmor` hook (offline audits) | `zizmor-action` (online audits) + `gh actions-lock --verify` | MIT |

**Rule of thumb for placement.** Put a check in prek only if it is offline, deterministic and runs in under about a second on a diff: secrets, Ruff, zizmor offline audits, and optionally Trivy on `.tf` changes. Anything that needs the network (advisory databases, AWS APIs, GitHub API) or is slow on the whole tree runs in CI. A scheduled weekly CI run of the SCA jobs catches new advisories on code that hasn't changed.

---

## 1. Secret scanning

### Gitleaks is in maintenance mode
- The Gitleaks README says it is "feature complete", future releases will be security fixes only, and the maintainer's focus has moved to Betterleaks. [gitleaks/gitleaks](https://github.com/gitleaks/gitleaks)
- Its last release is v8.30.1 (2026-03-21); before that, v8.30.0 (2025-11-26). [GitHub releases API](https://api.github.com/repos/gitleaks/gitleaks/releases)

### Betterleaks: recommended
- Written by Gitleaks' author Zach Rice and sponsored by Aikido. It is MIT-licensed. [betterleaks/betterleaks](https://github.com/betterleaks/betterleaks)
- **v2.0.0 has just shipped**: v2.0.2 came out on 2026-12-15 and v2.0.3 on 2026-12-16, after a long `v2.0.0-rc.*` series. [releases API](https://api.github.com/repos/betterleaks/betterleaks/releases)
- **v2 breaks compatibility with Gitleaks**, which doesn't matter for a greenfield repo but matters for copy-pasted Gitleaks snippets. [v2 migration guide](https://github.com/betterleaks/betterleaks/blob/main/docs/v2_migration.md)
  - `.gitleaks.toml` and `.gitleaksignore` are not auto-loaded. The config is chosen explicitly with `--config` or `BETTERLEAKS_CONFIG`.
  - `-v` now means *validate*, not verbose. Validation (`--validate`) and analysis (`--analyze`) make provider calls and are **off by default**, so the default scan is offline.
  - The commands are `git`, `fs` and `stdin`. Pre-commit-style use pipes the diff into `stdin --git-diff`.
  - **SARIF, CSV and JUnit reporters were removed**, so GitHub code-scanning upload is not native. JSON output is now an object with `findings[]`.
  - `gitleaks:allow` inline comments still work.
- The official `.pre-commit-hooks.yaml` provides the `betterleaks` (golang), `betterleaks-docker` and `betterleaks-system` hook ids. Each pipes `git diff --cached` into `betterleaks stdin --git-diff --redact`. [.pre-commit-hooks.yaml](https://raw.githubusercontent.com/betterleaks/betterleaks/main/.pre-commit-hooks.yaml)
- Tip: install the binary with mise and use `betterleaks-system` in prek, so prek doesn't build Go.

### TruffleHog: not recommended here
- AGPL-3.0 since v3, and contributions require a CLA. Its selling point is **live verification** against provider APIs, which is on by default (`--no-verification` turns it off). The verification calls are network noise and slow down a commit hook. [trufflesecurity/trufflehog](https://github.com/trufflesecurity/trufflehog)
- If you do use it in CI, the README recommends both `--fail` and `--fail-on-scan-errors`, because `--fail` alone exits 0 when it can't read commits. [README](https://github.com/trufflesecurity/trufflehog)

### Also on
GitHub secret scanning and push protection are free for public repositories. They are a server-side backstop, not a replacement for the local hook. *(Not re-verified in this pass. Check the repo's Security settings.)*

## 2. Dependency / SCA scanning

### Python: `uv audit` (preview)
- Announced on 2026-06-08. It audits the locked resolution against OSV for known vulnerabilities and for "adverse" statuses (deprecated, quarantined). Astral positions it as a uv-native replacement for `pip-audit`: 4-10x faster, with the caveat that a primed `pip-audit` cache is comparable. [astral.sh/blog/uv-audit](https://astral.sh/blog/uv-audit)
- **It is still a preview feature.** uv 0.13.7 (2026-11-03) and 0.13.8 (2026-11-12) list `uv audit` changes under "Preview features". The latest uv is 0.13.17 (2026-12-16). [CHANGELOG](https://github.com/astral-sh/uv/blob/main/CHANGELOG.md)
- CI-relevant flags: `--locked` (fail if `uv.lock` is stale), `--frozen`, `--ignore <ID>`, `--ignore-until-fixed <ID>` (the ignore lapses once a fix exists, which keeps the noise low), `--no-dev`/`--no-group`, and `--output-format text|json|sarif`. It requires the network and does not work offline. By default it audits all extras and groups. [uv CLI reference](https://docs.astral.sh/uv/reference/cli/#uv-audit)
- `UV_MALWARE_CHECK=1` (opt-in preview) checks OSV `MAL-` advisories during `uv sync`/`uv add` and aborts before install. The blog pairs it with dependency cooldowns (`exclude-newer` with a duration such as `7 days`). [blog](https://astral.sh/blog/uv-audit), [CLI reference](https://docs.astral.sh/uv/reference/cli/)
- `pip-audit` is still the fallback if the preview churns.

### TypeScript: `bun audit`
- Reads `bun.lock` (no `node_modules` needed) and queries the npm advisory endpoint. Flags: `--audit-level`, `--prod`/`--omit`, `--ignore <GHSA>` (CVE ids don't match), `--json`. Exit code 1 if findings remain. Filters are CLI-only, so wrap the command in a `package.json` script. [bun.com/docs/pm/cli/audit](https://bun.com/docs/pm/cli/audit)
- Bun's **Security Scanner API** (`[install.security] scanner = "<pkg>"` in `bunfig.toml`) can block `bun install` on `fatal` findings. A `warn` finding exits immediately in CI. [bun.com/docs/pm/security-scanner-api](https://bun.com/docs/pm/security-scanner-api)

### One tool for both: OSV-Scanner v2 (alternative)
- Apache-2.0, Google. Supports both **`uv.lock` and `bun.lock`** (plus `pylock.toml`). It does **not** cover Terraform. [supported lockfiles](https://google.github.io/osv-scanner/supported-languages-and-lockfiles/), [repo](https://github.com/google/osv-scanner)
- Latest is v2.8.0 (2026-12-17). [releases API](https://api.github.com/repos/google/osv-scanner/releases/latest)
- Choose it if you want one ignore file and one SARIF stream for both ecosystems. Otherwise the native tools add no extra binary and match the "modern tooling" preference.

### Dependabot
Dependabot (or Renovate) remains the remediation path. zizmor's `dependabot-cooldown` audit flags missing cooldowns (see §5). [zizmor audits](https://docs.zizmor.sh/audits/)

## 3. SAST

### Python: Ruff `S` rules
- Ruff implements 71 flake8-bandit rules (`S`), e.g. `S102` exec, `S105` hardcoded password, `S608` SQL string construction, `S101` assert. Enabling `select = ["S"]` and ignoring `S101` under `tests/` covers Bandit with no extra tool and runs in the existing Ruff hook. [Ruff rules](https://docs.astral.sh/ruff/rules/#flake8-bandit-s)

### TypeScript and cross-language: Opengrep (optional, CI only)
- An LGPL-2.1 fork of Semgrep CE v1.100.0. It reads Semgrep's rule format and supports Python, TS/TSX and JS among 30+ languages. Latest is v2.2.0 (2026-12-16), so it is actively maintained. [opengrep/opengrep](https://github.com/opengrep/opengrep), [releases API](https://api.github.com/repos/opengrep/opengrep/releases/latest)
- Licence nuance: since Dec 2024, Semgrep-maintained rules use the **Semgrep Rules License v1.0**, which is not open source but allows internal use. Opengrep ships no rules ("bring your own"). Running registry rules or your own rules internally on a personal repo is fine. [Semgrep vs Opengrep](https://semgrep.dev/docs/faq/comparisons/opengrep)
- Semgrep CE (engine still LGPL-2.1) is equally valid. Opengrep fits the "community-governed" preference better, and Semgrep moved some features out of CE.
- For a solo developer: add it once the TS backend has real input-handling code. Until then, Biome/oxlint rules plus `bun audit` cover most of the risk.

## 4. IaC scanning and IAM least privilege

### Trivy (`trivy config`): recommended, with supply-chain discipline
- Apache-2.0, single Go binary. It scans Terraform HCL, plan JSON and binary plan snapshots, evaluates variables and modules, and accepts `--tf-vars`. It is tfsec's successor. [Trivy Terraform coverage](https://trivy.dev/docs/latest/guide/coverage/iac/terraform/)
- Latest is v0.77.0 (2026-12-01). [releases API](https://api.github.com/repos/aquasecurity/trivy/releases)
- **OpenTofu:** `.tofu`/`.tofu.json` files have been supported since v0.64.0 via PR #8747, though the docs barely mention it and there were earlier user reports of `.tofu` files not being detected. OpenTofu-only language features may not be understood. [PR #8747](https://github.com/aquasecurity/trivy/pull/8747), [discussion #9804](https://github.com/aquasecurity/trivy/discussions/9804). Using `.tf` file names sidesteps this.
- **March 2026 supply-chain compromise (CVE-2026-33634, GHSA-69fq-xp46-6x23).** A malicious Trivy v0.69.4 was published, Docker Hub v0.69.5/0.69.6 were poisoned, and 76 of 77 `trivy-action` tags plus all `setup-trivy` tags were force-pushed to an infostealer. Some SHA-pinned `trivy-action` users were still hit because it called `setup-trivy` by a mutable tag. Aqua's guidance: pin to full SHAs and verify binaries with cosign/Rekor. [advisory](https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23)
- **Consequence for this repo:** install a pinned, checksum-verified Trivy version via mise. Don't use `trivy-action`/`setup-trivy`. zizmor's `unpinned-tools` audit flags `aquasecurity/setup-trivy` without a fixed `version`. [zizmor audits](https://docs.zizmor.sh/audits/)

### Checkov: alternative
- Apache-2.0, maintained by Prisma Cloud. Latest is 3.4.15 (2026-12-13). Supports Terraform, plan JSON and OpenTofu, and also scans GitHub Actions workflows. [bridgecrewio/checkov](https://github.com/bridgecrewio/checkov), [releases API](https://api.github.com/repos/bridgecrewio/checkov/releases/latest)
- It is a Python app: heavier start-up and more findings to triage. It suits CI rather than prek. Pick it only if Trivy's history is a deal-breaker. Running both doubles the noise.

### IAM least privilege: IAM Access Analyzer
- `aws-actions/terraform-aws-iam-policy-validator` (with the matching `tf-policy-validator` CLI from awslabs, MIT-0, last pushed 2026-10-29) extracts IAM policies from a **Terraform plan JSON**. It runs `VALIDATE_POLICY` and the custom checks `CHECK_NO_NEW_ACCESS`, `CHECK_ACCESS_NOT_GRANTED` and `CHECK_NO_PUBLIC_ACCESS`. [action](https://github.com/aws-actions/terraform-aws-iam-policy-validator), [CLI](https://github.com/awslabs/terraform-iam-policy-validator)
- Policy validation costs nothing extra. Custom policy checks cost **$0.002 per call**, which is negligible at this scale. [Access Analyzer pricing](https://aws.amazon.com/iam/access-analyzer/pricing/)
- Fit: it needs AWS credentials (OIDC role with `access-analyzer:ValidatePolicy`, `CheckNoNewAccess`, …) and a plan, so it belongs in the CI plan job, right after `terraform show -json`. Start with `VALIDATE_POLICY` plus `CHECK_ACCESS_NOT_GRANTED` (e.g. deny `iam:*` or `s3:DeleteBucket`). Those need no reference policy to maintain. Add `CHECK_NO_NEW_ACCESS` later if needed.

## 5. GitHub Actions hardening

### zizmor
- MIT. Latest is v1.33.1 (2026-11-22). It has 43 audits, including `template-injection`, `excessive-permissions`, `unpinned-uses`, `impostor-commit`, `artipacked`, `dangerous-triggers`, `known-vulnerable-actions`, `unpinned-tools`, `secrets-outside-env` and `dependabot-cooldown`. [zizmorcore/zizmor](https://github.com/zizmorcore/zizmor), [audits](https://docs.zizmor.sh/audits/), [releases API](https://api.github.com/repos/zizmorcore/zizmor/releases/latest)
- `unpinned-uses` defaults to hash-pinning **all** actions, including `actions/*`. It has **no effect on workflows covered by a workflow lockfile**, and neither do `impostor-commit`, `ref-confusion` or `ref-version-mismatch`. [audits](https://docs.zizmor.sh/audits/)
- prek: hook id `zizmor`, documented as working with prek. Without `GH_TOKEN` it runs offline audits only, which suits a commit hook. CI: `zizmorcore/zizmor-action` with a token for the online audits, plus SARIF upload (`security-events: write`). SARIF mode doesn't fail the job, so gate it with a ruleset or use the plain exit code. [integrations](https://docs.zizmor.sh/integrations/)

### Workflow dependency lockfiles (new, GA)
- GitHub's `.github/workflows/actions.lock` is generated by `gh extension install github/gh-actions-lock` followed by `gh actions-lock`. It pins every action, **including transitive ones**, to a commit, and records owner and repo IDs so a renamed or recreated repo is rejected. Workflows keep readable tags. Dependabot regenerates the lock entry in its PRs. Reusable workflows are *not* covered and still need a full SHA. [concepts](https://docs.github.com/en/actions/concepts/security/workflow-dependency-lockfiles), [how-to](https://docs.github.com/en/actions/how-tos/secure-your-work/lock-workflow-dependencies)
- Public preview started on 2026-10-14. GA came on 2026-10-28 for the Free, Team and Enterprise Cloud plans, together with a "Require lockfile" policy. [GA changelog](https://github.blog/changelog/2026-10-28-github-actions-workflow-lockfiles-are-generally-available)
- The transitive pinning is exactly what defeated SHA-pinned `trivy-action` users in March 2026.
- Also enable the repo setting **"Require actions to be pinned to a full-length commit SHA"**. Locked dependencies satisfy it automatically. [repo Actions settings](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/managing-github-actions-settings-for-a-repository)

### OIDC scoping (AWS)
- The trust policy must condition on `token.actions.githubusercontent.com:aud = sts.amazonaws.com` **and** on `:sub`. Use `StringEquals` on exact subjects such as `repo:hslev/aws-learning-journey:environment:prod` or `...:ref:refs/heads/main`. Avoid `repo:owner/repo:*`, because it admits any branch, PR or environment. Gate deploy roles behind GitHub Environments with branch restrictions. Workflow `permissions:` should be `id-token: write` plus `contents: read`, set per job. [GitHub OIDC in AWS](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws)
- Repos created after 2026-07-15 (or ones that opt in) get **immutable-ID `sub` claims** (`repo:owner@<id>/repo@<id>:…`). Check which format this repo emits before writing the trust policy. [same page](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws)
- Use separate read-only plan and deploy roles (the PR plan job should not be able to apply). zizmor's `excessive-permissions` and `secrets-outside-env` enforce the workflow side.

## 6. prek fit

- prek is at v0.6.1 (2026-12-07). It supports `repo: builtin` Rust-native, offline hooks (e.g. `check-added-large-files`, `check-yaml`, `trailing-whitespace`; list them with `prek util list-builtins`) and has workspace/monorepo support. [prek.j178.dev](https://prek.j178.dev/), [built-in hooks](https://prek.j178.dev/built-in-hooks/), [releases API](https://api.github.com/repos/j178/prek/releases/latest)
- Suggested prek set: builtin hygiene hooks (including private-key detection if present in `list-builtins`), `betterleaks-system`, Ruff (with `S`), `zizmor`, and optionally `trivy config` restricted to `\.tf$`. The same hooks rerun in CI via `prek run --all-files`, so local and CI stay identical.
- CI-only jobs: `uv audit --locked`, `bun audit`, `betterleaks git` (full history), Opengrep, Trivy + IAM policy validator on the plan, zizmor online, and `gh actions-lock --verify`. Add a weekly `schedule:` trigger for the SCA jobs.

## Open points / caveats

- `uv audit` is preview. Its interface may change, so pin the uv version and keep `pip-audit` (or OSV-Scanner) as a fallback.
- Betterleaks v2 is two days old and has no SARIF output. If code-scanning integration matters, convert its JSON or accept log-only output.
- The supported `sub`-claim format (immutable IDs vs names) for this repo should be checked when the OIDC role is built.
