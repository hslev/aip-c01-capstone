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

<!-- Filled by the frontend gates ticket. -->

## IaC

<!-- Filled by the IaC gates ticket. -->

## Security

- No secret is ever committed; Betterleaks fails on any finding, at any confidence.
  *Why:* the repo is private with no GHAS, so there is no push protection behind us (#32). [tool: Betterleaks in `check` (`//:scan-secrets`) and prek; full history in CI]
- No private key and no file over 500 KiB is committed.
  *Why:* obvious mistakes are cheapest to stop before the commit exists. [tool: prek builtins `detect-private-key`, `check-added-large-files`]
- GitHub workflows pass zizmor offline; medium severity and up fails.
  *Why:* workflows run with repo credentials, so injection and over-broad permissions are real paths in. [tool: zizmor `--offline` in `check` (`//:zizmor`) and prek; online in CI]
- No package version younger than 7 days is installed: uv `exclude-newer = "7 days"`, bun `minimumReleaseAge`, Dependabot cooldown, all aligned.
  *Why:* most malicious releases are caught and yanked within days. [tool: uv `exclude-newer` (planted-index test in `repo-checks`)]
- A security fix that can't wait gets a per-package exception in `exclude-newer-package`, with a comment naming the advisory.
  *Why:* the release age must not block a patch for a known vulnerability. [review]
- `UV_MALWARE_CHECK=1` stays set in `mise.toml`; it is never bypassed with `UV_MALWARE_CHECK=0`.
  *Why:* uv checks OSV's malicious-package feed before installing. [review]
- Thresholds: secrets, any finding fails. SCA (`uv audit`, `bun audit`): any advisory with a fix fails at every severity, one without a fix fails at HIGH/CRITICAL. Trivy config: HIGH/CRITICAL. IAM validator: `ERROR`, `SECURITY_WARNING`. zizmor: medium and up. Ruff `S`: blocking, `S101` allowed in tests only.
  *Why:* each gate fails on exit code, since there is no SARIF view (#32). [tool: each gate's own flags]
- Suppressions are inline only, never a baseline file. Each names its rule and ends with `# why: <one-line reason>; expires: YYYY-MM-DD`, e.g. `x = f()  # noqa: S603  # why: fixed argv, no shell; expires: 2027-03-31`. Betterleaks uses its own marker on the line, `# betterleaks:allow`, plus the same `why`/`expires` tail.
  *Why:* an exception without a reason and an end date becomes permanent. [tool: suppression-expiry config guard, once added; until then review]
- Trivy is installed as a pinned binary through mise, never through `trivy-action`.
  *Why:* `trivy-action` tags were hijacked (CVE-2026-33634). [review]
- Named fallbacks, not configured: Gitleaks (for Betterleaks), pip-audit (for `uv audit`).
  *Why:* both picks are new; the fallbacks are the mature tools they replace. [review]

## Testing

- A gate counts only once a planted-violation fixture proves it fails and names the rule.
  *Why:* a gate that can't fail is decoration. [tool: `repo-checks` planted-violation suite]

## Contracts

<!-- Filled by the contracts ticket. -->

## Cost

<!-- Filled by the cost and review-rules tickets. -->
