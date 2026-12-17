# IaC lint, security-scan and test tooling for OpenTofu

Research for [IaC lint, security-scan and test tooling for OpenTofu (#35)](https://github.com/hslev/aws-learning-journey/issues/35).
Researched 2026-12-17 against primary sources (upstream GitHub repos, release metadata, official docs) and the local `mise` registry (mise 2026.12.10).

Baseline from [Terraform or OpenTofu? (#27)](https://github.com/hslev/aws-learning-journey/issues/27): OpenTofu 1.13.11 pinned via mise, `.tf` files only, `hashicorp/aws ~> 6.75`, plus `hashicorp/awscc` for prompt versions only.

## Answer

| Category | Pick | Install (mise) | Latest (2026-12-17) |
| --- | --- | --- | --- |
| Format / validate | `tofu fmt -check -recursive`, `tofu validate` | `opentofu` (aqua) | 1.13.11 in mise; **1.13.12 released today** |
| Lint | tflint + bundled `terraform` ruleset (`recommended`) + `tflint-ruleset-aws` | `tflint` (aqua); ruleset via `tflint --init` | tflint 0.66.0, ruleset-aws 0.50.0 |
| Security scan | **trivy `config`** as the primary scanner; checkov optional, added only if Bedrock Agents coverage matters | `trivy` (aqua); `checkov` (aqua or pypi) | trivy 0.77.0, checkov 3.4.15 |
| Tests | native `tofu test`: `command = plan` and `mock_provider` by default, a few real `apply` runs for critical modules. No Terratest. | built in | — |
| Docs | terraform-docs in `inject` mode, only for reusable modules | `terraform-docs` (aqua) | 0.25.1 |
| Editor | OpenTofu VS Code extension (bundles `tofu-ls`); no `terraform-ls` | extension self-contained; `tofu-ls` in aqua for other editors | tofu-ls 0.5.3, extension 0.6.3 |

Every pick installs through mise's aqua backend except Terratest, which is a Go library and not a CLI. Every pick is a plain CLI with exit codes, so all of them fit mise tasks and prek `repo: local` hooks.

## Availability in mise

Checked with `mise registry` and `mise ls-remote`:

- `opentofu` → `aqua:opentofu/opentofu`, latest listed 1.13.11. Upstream tagged [v1.13.12](https://github.com/opentofu/opentofu/releases/tag/v1.13.12) on 2026-12-17, so a patch bump is due.
- `tflint` → `aqua:terraform-linters/tflint` (0.66.0).
- `trivy` → `aqua:aquasecurity/trivy` (0.77.0).
- `checkov` → `pypi:checkov aqua:bridgecrewio/checkov` (3.4.15).
- `terraform-docs` → `aqua:terraform-docs/terraform-docs` (0.25.1).
- `conftest` → `aqua:open-policy-agent/conftest` (0.71.1). Not recommended; see below.
- `prek` → `aqua:j178/prek` (latest upstream v0.6.1).
- `tofu-ls` has no short registry name, but `aqua:opentofu/tofu-ls` resolves (0.5.3).
- `tfsec` is still in the registry but has been folded into trivy. Do not use it.
- KICS and Terratest are not in the registry.

## Formatting and validation

- `tofu fmt -check -recursive` and `tofu validate` are the floor and cost nothing. `validate` needs `tofu init -backend=false` first so that provider schemas are present.
- Beyond these two, the extra value comes from tflint (provider-aware rules, unused declarations, naming) and the scanner. No other formatter is needed.

## Lint: tflint + tflint-ruleset-aws

**OpenTofu compatibility: works, but not officially supported.**

- tflint uses its own fork of the Terraform parser and documents support only for "Terraform v1.x syntax", up to Terraform v1.17 as of v0.66.0 ([compatibility.md](https://github.com/terraform-linters/tflint/blob/master/docs/user-guide/compatibility.md), [v0.66.0 release](https://github.com/terraform-linters/tflint/releases/tag/v0.66.0)).
- Maintainers have repeatedly declined OpenTofu-specific work:
  - [#2194](https://github.com/terraform-linters/tflint/issues/2194), about OpenTofu variables in backend configs: "no plans to support OpenTofu at this time".
  - [#2609](https://github.com/terraform-linters/tflint/issues/2609), `.tofu` extension support: closed as not planned in 2026-07. tflint **silently skips `.tofu` files**.
  - The longer thread is [discussion #1826](https://github.com/terraform-linters/tflint/discussions/1826).
- Dynamic provider `for_each` (an OpenTofu 1.9 feature) was fixed in [#2318](https://github.com/terraform-linters/tflint/issues/2318).
- Consequence: the `.tf`-only decision from #27 is what keeps tflint usable. OpenTofu-only constructs, such as early evaluation of variables in `backend`/`module.source`, may give false positives or be ignored. A CODING_STANDARDS rule could say "no `.tofu` files". If a rule misfires on an OpenTofu-only feature, disable that rule rather than drop the tool.
- No OpenTofu-specific fork or ruleset exists (GitHub search for `tflint-ruleset-opentofu` returns nothing).

**Rulesets to enable:**

- Bundled `terraform` ruleset, `preset = "recommended"`. This is the default for the bundled plugin ([config doc](https://github.com/terraform-linters/tflint-ruleset-terraform/blob/main/docs/configuration.md)). Optionally use `preset = "all"` for stricter naming and documentation rules (`terraform_naming_convention`, `terraform_documented_variables`, `terraform_standard_module_structure`).
- `tflint-ruleset-aws` 0.50.0 (requires tflint ≥ 0.46). It is fetched by `tflint --init` from GitHub releases, not by mise, so pin its `version` in `.tflint.hcl`. The defaults give about 700 SDK-derived "invalid value" rules plus "previous generation type" and "deprecated runtime" rules ([rules list](https://github.com/terraform-linters/tflint-ruleset-aws/blob/master/docs/rules/README.md)). Opt-in rules worth enabling:
  - `aws_provider_missing_default_tags` / `aws_resource_missing_tags`: enforce a tag set.
  - `aws_iam_policy_attachment_exclusive_attachment`
  - `aws_security_group_inline_rules`, `aws_security_group_rule_deprecated`: push toward `aws_vpc_security_group_*_rule`.
  - `aws_iam_role_deprecated_policy_attributes`
  - `aws_write_only_arguments` / `aws_ephemeral_resources`: steer secrets toward write-only and ephemeral forms. These rules are documented as valid for Terraform 1.10/1.11+, and OpenTofu 1.11+ supports both features.
  - Leave deep checking (live AWS API calls) off. It needs credentials and slows the hook.
- The ruleset has **no Bedrock or AgentCore rules** (no matching files in the v0.50.0 tree) and nothing for `awscc`.

**Alternatives:** none current-generation for Terraform/OpenTofu HCL linting. tflint is the de facto standard.

## Security / misconfiguration scan: trivy vs checkov

| | trivy `config` | checkov |
| --- | --- | --- |
| OpenTofu | Parses `.tf` HCL and plan JSON/snapshots ([terraform coverage](https://github.com/aquasecurity/trivy/blob/main/docs/guide/coverage/iac/terraform.md)). Not version-specific, so `.tf` with OpenTofu works. | README lists OpenTofu as a supported format ([README](https://github.com/bridgecrewio/checkov/blob/main/README.md), changelog "Add OpenTofu" [#6627](https://github.com/bridgecrewio/checkov/pull/6627)). |
| AWS coverage | Checks in [trivy-checks](https://github.com/aquasecurity/trivy-checks), about 33 AWS services (S3, IAM, KMS, Lambda, EC2, ECR, ECS, EKS, RDS, DynamoDB, CloudTrail, …). | 366 Terraform AWS resource checks plus 80 graph checks. |
| Bedrock / AgentCore | **None.** No bedrock, sagemaker or agentcore checks. | **Two Bedrock checks**, both on `aws_bedrockagent_agent`: CKV_AWS_373 (CMK encryption) and CKV_AWS_383 (guardrail attached). Nothing for AgentCore. |
| `awscc` provider | None | None |
| Inline suppression | `#trivy:ignore:<id>` comment directly above the resource. Accepts the AVD ID or long ID (e.g. `aws-s3-enable-logging`), supports **expiry dates** (`:exp:2027-03-01`) and workspace scoping ([config doc](https://github.com/aquasecurity/trivy/blob/main/docs/guide/scanner/misconfiguration/config/config.md)). Also `.trivyignore.yaml`. | `#checkov:skip=CKV_AWS_20:reason` inside the resource block; the reason is shown in output ([suppression doc](https://github.com/bridgecrewio/checkov/blob/main/docs/2.Basics/Suppressing%20and%20Skipping%20Policies.md)). No expiry. |
| Runtime | Single Go binary. Downloads the checks bundle from `ghcr.io/aquasecurity/trivy-checks` every 24 h and falls back to the bundle embedded in the binary when offline ([builtin checks](https://github.com/aquasecurity/trivy/blob/main/docs/guide/scanner/misconfiguration/check/builtin.md)). Also downloads remote modules during scans. | Python; heavier, slower start. aqua binary is available. |
| Extra value | The same binary covers secret scanning and later container image/SBOM scanning for agent containers. | Broadest policy set; graph checks. |

**Recommendation:** trivy `config` as the single required scanner. It is one binary, has expiring suppressions (which fits a "every suppression has a reason and an expiry" checkable rule), and the same tool will be reused for container images. Neither scanner understands AgentCore or `awscc`, so security for those resources rests on review and IAM least-privilege tests (see below). Add checkov only if `aws_bedrockagent_agent` (classic Bedrock Agents) ends up in the stack: its two checks are the only Bedrock-aware coverage in either tool. Running both scanners doubles suppression syntax for little gain.

Other scanners considered:
- tfsec: merged into trivy; legacy.
- KICS: not in the mise registry.
- terrascan: archived upstream.
- conftest/OPA: custom policy authoring. Too costly at 9 h/week unless a project-specific rule cannot be expressed in tflint or trivy. trivy can also run custom Rego checks if that ever happens.

## Tests

| Option | What it gives | Cost |
| --- | --- | --- |
| Plan only (`tofu plan` in CI) | Catches schema and provider errors | ~0 |
| **`tofu test`, `command = plan` + `mock_provider`** | Fast, credential-free unit tests of module logic: variable validation (`expect_failures`), computed names/tags, `for_each` shapes, IAM policy documents. Mocks auto-generate computed attributes; `override_resource`/`override_data`/`override_module` pin specific values ([tofu test docs](https://github.com/opentofu/opentofu/blob/v1.13.12/website/docs/cli/commands/test/index.mdx)). | Low. HCL only, runs in a prek pre-push hook or a CI job in seconds. |
| `tofu test`, `command = apply` (default) | Real create/assert/destroy against AWS | Medium: needs credentials, costs money, takes minutes. Use sparingly (e.g. one test per critical module, run manually or nightly). |
| Terratest | Go tests that drive the `tofu` binary (falls back to `tofu` when `terraform` is absent; [cmd.go](https://github.com/gruntwork-io/terratest/blob/main/modules/terraform/cmd.go)) and can make post-deploy HTTP/SDK assertions. v2.0.0 (2026-09) split into 16 Go modules ([release](https://github.com/gruntwork-io/terratest/releases/tag/modules%2Fcore%2Fv2.0.0)). | High: a second language and toolchain, plus slow real-infra tests. Not justified for a solo 9 h/week project. Agent behaviour is better tested in the application's own test suite. |

**Recommendation:** native `tofu test`. Default every run to `command = plan` with `mock_provider "aws"` (and `"awscc"`), and add real `apply` runs only for modules where wiring correctness matters. Use the `.tftest.hcl` extension rather than `.tofutest.hcl`, which keeps the "no `.tofu*` files" rule uniform.

## Docs: terraform-docs

terraform-docs 0.25.1 generates input/output/provider tables and can `inject` them between markers in an existing README. It ships a pre-commit hook and has an `--output-check` mode for CI ([README](https://github.com/terraform-docs/terraform-docs/blob/master/README.md)). It reads `.tf` HCL, so `.tf`-only OpenTofu works.

**Recommendation:** worth it only for reusable modules under `modules/` and **not** for root stacks. Run it in `inject` mode with `--output-check` in the hook so that README drift fails, rather than having the hook rewrite files. If there are only one or two internal modules, it is fine to skip it and rely on `description` on every variable and output (enforced by tflint `terraform_documented_variables`/`_outputs`).

## Editor / agents: tofu-ls vs terraform-ls

- [`tofu-ls`](https://github.com/opentofu/tofu-ls) is the official OpenTofu language server, forked from terraform-ls. It is still marked **[WIP]**, but it is actively developed (last commit 2026-11-24, release v0.5.3).
- The [OpenTofu VS Code extension](https://github.com/opentofu/vscode-opentofu) (v0.6.3) bundles `tofu-ls` and is self-contained. It provides validation of `.tf`/`.tfvars` that is aware of the OpenTofu version and provider versions, and it reads provider schemas from `.terraform`.
- `terraform-ls` follows Terraform's language rather than OpenTofu's, so it will flag or miss OpenTofu-only constructs. Don't install both extensions at once, because they claim the same files.
- For agent or CLI use, `tofu-ls` installs via `aqua:opentofu/tofu-ls`.

**Recommendation:** the OpenTofu VS Code extension, with the HashiCorp Terraform extension disabled for this workspace. Pin `aqua:opentofu/tofu-ls` in mise only if an agent or another editor needs the server binary.

## Fit with mise tasks and prek

All picks are CLIs with non-zero exit on failure, so they fit `mise` tasks and prek `repo: local` / `language: system` hooks, using the mise-pinned binaries. prek also supports native `prek.toml` ([README](https://github.com/j178/prek/blob/master/README.md)). Suggested split, without designing the wiring:

- pre-commit (fast): `tofu fmt -check`, `tflint`, `trivy config`, `terraform-docs --output-check`
- pre-push or CI: `tofu validate`, `tofu test` (plan + mocks)
- manual or nightly: `tofu test` apply runs

One caveat: the tflint plugin download (`tflint --init`) and the trivy checks bundle download both happen outside mise. Cache them in CI, and use `GITHUB_TOKEN` for `tflint --init` to avoid rate limits.

## Candidate CODING_STANDARDS rules (checkable)

- No `.tofu`, `.tofu.json` or `.tofutest.hcl` files. (tflint ignores them silently.)
- `tofu fmt -check -recursive` and `tflint` pass with zero findings.
- `trivy config` passes. Every `trivy:ignore` carries an `exp:` date and a reason comment on the same block.
- Every module has at least one `tofu test` file; plan-mode tests use `mock_provider`.
- Every variable and output has a `description`.

## Sources

- tflint compatibility: https://github.com/terraform-linters/tflint/blob/master/docs/user-guide/compatibility.md
- tflint OpenTofu issues: [#2609](https://github.com/terraform-linters/tflint/issues/2609), [#2194](https://github.com/terraform-linters/tflint/issues/2194), [#2318](https://github.com/terraform-linters/tflint/issues/2318), [discussion #1826](https://github.com/terraform-linters/tflint/discussions/1826)
- tflint-ruleset-aws rules: https://github.com/terraform-linters/tflint-ruleset-aws/blob/master/docs/rules/README.md
- tflint-ruleset-terraform presets: https://github.com/terraform-linters/tflint-ruleset-terraform/blob/main/docs/configuration.md
- trivy Terraform coverage: https://github.com/aquasecurity/trivy/blob/main/docs/guide/coverage/iac/terraform.md
- trivy inline ignores: https://github.com/aquasecurity/trivy/blob/main/docs/guide/scanner/misconfiguration/config/config.md
- trivy checks bundle: https://github.com/aquasecurity/trivy/blob/main/docs/guide/scanner/misconfiguration/check/builtin.md
- trivy-checks AWS services: https://github.com/aquasecurity/trivy-checks/tree/main/checks/cloud/aws
- checkov README and Bedrock checks: https://github.com/bridgecrewio/checkov/blob/main/README.md, `checkov/terraform/checks/resource/aws/BedrockAgentEncrypted.py`, `BedrockGuardrails.py`
- checkov suppressions: https://github.com/bridgecrewio/checkov/blob/main/docs/2.Basics/Suppressing%20and%20Skipping%20Policies.md
- OpenTofu `tofu test`: https://github.com/opentofu/opentofu/blob/v1.13.12/website/docs/cli/commands/test/index.mdx
- Terratest v2.0.0: https://github.com/gruntwork-io/terratest/releases
- terraform-docs: https://github.com/terraform-docs/terraform-docs
- tofu-ls / vscode-opentofu: https://github.com/opentofu/tofu-ls, https://github.com/opentofu/vscode-opentofu
- prek: https://github.com/j178/prek
