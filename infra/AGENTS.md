# infra/

OpenTofu for every AWS resource: one state per `stacks/<stack>/`, reusable concepts in a flat `modules/<module>/`.

- Before writing IaC: `CODING_STANDARDS.md` beside this file.
- Stacks apply in this order, and each reads only stacks before it: `bootstrap` (state bucket, OIDC, budget, alarm email, Marketplace model agreements) → `foundation` (Cognito, shared event bus, account-level logging and Transaction Search) → `claims-handling`, `portfolio-analytics` → `web`.
- Cross-stack values: the producer writes SSM parameters; a consumer reads its data-only `<stack>-contract` module. Contexts read only `foundation-contract`, which passes on what they need from `bootstrap-contract`; only `web` reads a context's contract.
- Run gates with `mise run //infra:<task>`; new stacks and modules are found automatically.
- New alarm: an entry in the stack's `local.alarms` (`alarms.tf`), notifying `module.foundation.ops_alarm_topic_arn`. Never `budget-alarm`: any message there fires the kill switch.
- New stateful resource: `prevent_destroy`, and its address in the stack's `tests/destroy_guard/must_survive.txt`.
- New provider: rerun `tofu providers lock -platform=darwin_arm64 -platform=linux_amd64` in the stack, or `validate` fails on the read-only lockfile.
- First apply of `bootstrap` to a new account (or re-checking it): `mise run //infra:bootstrap:dev`, a human-only wizard (#57).
- Real applies need `MISE_ENV=dev` (sets `TF_VAR_environment` and a separate `TF_DATA_DIR`).
- CI: `.github/workflows/plan.yml` (a required check on every PR) and `apply.yml` (push to `main`) repeat the same steps (keep both copies in step) and run `scripts/deploy.sh`: every stack in order, IAM gate on each, then on `main` the site; after `claims-handling` it also runs `//infra:macie:configure`. They skip AWS unless `repo_checks.deploy_paths` lists a changed file. A new file a stack, a zip or the site is built from: add it there. A new stack: add it to the list in `scripts/deploy.sh`.
- `claims-handling`'s apply invokes two functions: the migrator, then the Policy's ingestion (`policy_functions.tf`), which fails the apply when a passage isn't indexed. The migrator also fills the empty `policy-index` secret; never write it by hand.
- A contract module's keys are its `keys.json`; CI looks them up before it plans a stack that reads them.
- Plan/apply `bootstrap` like CI does (#61): `MISE_ENV=dev mise run //infra:plan` (writes `plan.tfplan` + `plan.json`), then `//infra:validate-iam` (IAM Access Analyzer gate, real AWS), then `MISE_ENV=dev mise run //infra:apply` (applies exactly that plan). A change to the CI roles' own rights must be applied this way, with SSO, before CI can use it.
- IAM gate blocks on a finding you accept? Add an `iam-validator` entry to the root `audit-ignores.toml` (finding code, exact plan addresses, reason, expiry). Never use the tool's `--ignore-finding`: it matches bare resource names that every module instance shares.
- A module with its own `tests/` needs its own `.terraform.lock.hcl` (same two platforms).
- Plan/apply `bootstrap` only after `mise run //backend/tooling/cost-guard:build` (the Lambda zip). A new resource kind also needs rights for CI: in `ci_policies.tf` for `bootstrap` itself (`ci_infra_read`, `ci_apply`), in `ci_stack_policies.tf` for any other stack (a read and a manage policy).
- Kill switch fired (budget at 100 %, every `Project`-tagged role denied)? The ONLY way back: `MISE_ENV=dev mise run //infra:cost-guard:reset` with the owner's SSO credentials. It prints the released roles, turns Macie back on, and exits non-zero if any are still denied or Macie is still paused: rerun, unless a role is named `(legacy-inline-deny)`: a pre-#63 guard denied it, so delete its inline `cost-guard-deny-all` policy with SSO, then rerun. A kill-switch run that fails naming a role `(policy-quota-full)` left that role NOT denied (its managed-policy quota, 20 by default, is full): free a slot or delete the role. Never detach or delete the managed `<project>-<env>-cost-guard-deny-all` policy or the `CostGuardDenied` tag by hand (the apply role is denied both).
- Kill-switch smoke test (real AWS, SSO only, briefly denies every project role and pauses Macie, which cancels its jobs): `mise run //backend/tooling/cost-guard:test:cloud`.
