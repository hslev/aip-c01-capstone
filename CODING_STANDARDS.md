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

- OpenTofu code lives in `infra/stacks/<stack>/` (one state each, one folder per stack, no workspaces) and a flat `infra/modules/<module>/`.
  *Why:* small state-isolated stacks limit blast radius; one config root holds every IaC gate. [review]
- OpenTofu files use `.tf` / `.tftest.hcl` only; no `.tofu` files.
  *Why:* tflint and trivy silently skip `.tofu`, so it would hide code from every gate. [tool: `no-tofu-files` in `//infra:lint`]
- `required_version = "~> 1.13"` and `hashicorp/aws ~> 6.75`; the exact binary is pinned in mise and `.terraform.lock.hcl` is committed with `darwin_arm64` + `linux_amd64` hashes.
  *Why:* the same provider build runs locally and in CI; bumps are deliberate. [tool: `tofu init -lockfile=readonly` in `//infra:validate`]
- Code passes `tofu fmt -check`, `tofu validate` and tflint (`recommended` + `tflint-ruleset-aws`).
  *Why:* one style; catches invalid references and AWS-specific mistakes before plan. [tool: `//infra:lint`, `//infra:validate`, prek]
- No HIGH or CRITICAL trivy finding; a suppression is `#trivy:ignore:<id>:exp:<yyyy-mm-dd>` plus a reason.
  *Why:* misconfigurations block merge, and exceptions expire. [tool: `//infra:scan`; reason and expiry: review until the suppression config guard lands]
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
- Third-party modules are wrapped in one of our modules and pinned to an exact version.
  *Why:* the community modules don't cover our services, and a floating version changes infra silently. [review]

Named fallback: an allowlist script over `source =` lines if tflint-ruleset-opa (experimental) breaks.

## Security

<!-- Filled by the security gates ticket. -->

## Testing

- A gate counts only once a planted-violation fixture proves it fails and names the rule.
  *Why:* a gate that can't fail is decoration. [tool: `repo-checks` planted-violation suite]

## Contracts

<!-- Filled by the contracts ticket. -->

## Cost

<!-- Filled by the cost and review-rules tickets. -->
