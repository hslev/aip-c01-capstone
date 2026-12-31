# Infra coding standards

The rules every change under `infra/` is held to. Rule format, IDs and the rules that span every area: [root `CODING_STANDARDS.md`](../CODING_STANDARDS.md).

## IaC

- **`stack-and-module-layout`** · OpenTofu code lives in `infra/stacks/<stack>/` (one state each, one folder per stack, no workspaces) and a flat `infra/modules/<module>/`.
  - *Why:* small state-isolated stacks limit blast radius; one config root holds every IaC gate.
  - *Enforced:* review
- **`no-tofu-files`** · OpenTofu files use `.tf` / `.tftest.hcl` only; no `.tofu` files.
  - *Why:* tflint and trivy silently skip `.tofu`, so it would hide code from every gate.
  - *Enforced:* `no-tofu-files` in `//infra:lint` · fixture `planted/iac-tofu-file`
- **`provider-pins`** · `required_version = "~> 1.13"` and `hashicorp/aws ~> 6.75`; the exact binary is pinned in mise and `.terraform.lock.hcl` is committed with `darwin_arm64` + `linux_amd64` hashes.
  - *Why:* the same provider build runs locally and in CI; bumps are deliberate.
  - *Enforced:* `tofu init -lockfile=readonly` in `//infra:validate` (no fixture: see `gates-without-fixtures`)
- **`tofu-fmt-validate-tflint`** · Code passes `tofu fmt -check`, `tofu validate` and tflint (`recommended` + `tflint-ruleset-aws`).
  - *Why:* one style; catches invalid references and AWS-specific mistakes before plan.
  - *Enforced:* `//infra:lint`, `//infra:validate`, prek · fixture `planted/iac-tofu-fmt` · fixture `planted/iac-validate-undeclared-reference` · fixture `planted/iac-tflint-unused-variable`
- **`trivy-no-high`** · No HIGH or CRITICAL trivy finding; a suppression is `#trivy:ignore:<id> -- <why> (expires YYYY-MM-DD)` on the line above the resource.
  - *Why:* misconfigurations block merge, and exceptions expire.
  - *Enforced:* `//infra:scan`, suppression guard · fixture `planted/iac-public-bucket` · fixture `planted/suppression-trivy-reasonless`
- **`modules-never-call-modules`** · Modules never call modules; only stacks compose modules.
  - *Why:* keeps the module tree flat and each module a leaf.
  - *Enforced:* `opa_deny_module_call_in_module` · fixture `planted/iac-module-calls-module`
- **`ssm-contract-modules`** · Stacks never use `terraform_remote_state` or look up OpenTofu-managed resources by name or tag; a producer writes SSM parameters under `/<project>/<env>/<stack>/<key>` and consumers read its data-only `<stack>-contract` module.
  - *Why:* the contract module is the stack's published interface; consumers need `ssm:GetParameter`, not read access to another stack's state.
  - *Enforced:* `opa_deny_terraform_remote_state`; lookups: review · fixture `planted/iac-terraform-remote-state`
- **`one-way-stack-wiring`** · Context stacks read only `foundation-contract`; only the `web` stack reads a context's contract or `dev-tools-contract`.
  - *Why:* wiring stays one-way: `bootstrap` → `foundation` → contexts → `dev-tools` → `web`.
  - *Enforced:* `opa_deny_context_reads_non_foundation_contract`, `opa_deny_context_contract_outside_web`, `opa_deny_dev_tools_contract_outside_web` · fixture `planted/iac-context-reads-other-contract` · fixture `planted/iac-context-contract-outside-web` · fixture `planted/iac-dev-tools-contract-outside-web`
- **`dev-only-in-dev-tools`** · Anything that may exist only in `dev` lives in the `dev-tools` stack, whose `environment` accepts only `dev`.
  - *Why:* a switch per resource reaches `prod` the day one is forgotten; a whole stack that refuses can't (`docs/adr/0008-dev-only-infrastructure-in-one-stack.md`).
  - *Enforced:* `tofu test` (`dev_tools_never_exist_outside_dev`) for the stack; what belongs in it: review
- **`deep-modules`** · A module is a deep concept (`python-lambda`, `agent-runtime`, ...), never a wrapper around one resource; otherwise inline the resources in the stack, grouped by concern. Modules declare no providers.
  - *Why:* a thin wrapper adds an interface without hiding anything.
  - *Enforced:* review
- **`aws-pg-file-set`** · Files follow the AWS-PG set: `versions.tf`, `providers.tf` (stacks only), `main.tf` or per-concern files, `variables.tf`, `outputs.tf`, `locals.tf`.
  - *Why:* every stack reads the same way.
  - *Enforced:* review
- **`snake-case-singular`** · Names are snake_case and singular; a module's only resource of a type is named `this` or `main`.
  - *Why:* predictable addresses.
  - *Enforced:* tflint `terraform_naming_convention` for snake_case; rest review (shares the tflint fixture: see `gates-without-fixtures`)
- **`for-each-and-enabled`** · Multiple instances use string-keyed `for_each`; a 0/1 instance uses `lifecycle { enabled }`, not `count`.
  - *Why:* stable addresses when the set changes.
  - *Enforced:* review
- **`typed-variables`** · Variables are typed (`object()` with `optional()`) and carry `validation` where values are constrained.
  - *Why:* bad input fails at plan, with a message.
  - *Enforced:* tflint `terraform_typed_variables`; validation: review (shares the tflint fixture: see `gates-without-fixtures`)
- **`refactor-blocks`** · Refactors use `moved`, `removed` and `import` blocks, never `tofu state` commands.
  - *Why:* the change is reviewed and replayed in every environment.
  - *Enforced:* review
- **`provider-guards-and-tags`** · Every stack's provider sets `allowed_account_ids` and `default_tags` with `Project`, `Environment`, `BoundedContext`, `Stack`, `ManagedBy` and `Version` (the root `VERSION` file, `trimspace(file("${path.root}/../../../VERSION"))`, so it changes once per release; never a git SHA, which would put a diff on every resource on every merge).
  - *Why:* an apply can't hit the wrong account, and every resource is attributable (and caught by `cost-guard`).
  - *Enforced:* review; `bootstrap`: `tofu test`
- **`backend-key-per-env`** · The backend `key` is `"${var.environment}/<stack>.tfstate"` (early-evaluated; `MISE_ENV` sets `TF_VAR_environment`) with `use_lockfile = true`; per-env sizing lives in `envs/<env>.tfvars`.
  - *Why:* switching environment never edits files.
  - *Enforced:* review
- **`prevent-destroy`** · Stateful resources set `lifecycle { prevent_destroy = true }` (and deletion protection where the service has it), listed in the stack's `tests/destroy_guard/must_survive.txt`.
  - *Why:* a bad plan must not delete data or state.
  - *Enforced:* `assert-prevent-destroy.sh` in `//infra:test` · fixture `planted/iac-missing-prevent-destroy`
- **`state-machine-error-names`** · A Step Functions definition is JSONata in `infra/stacks/<stack>/state_machines/<name>.asl.json`, filled by `templatefile`; its `Retry` and `Catch` name only ADR 0003's six categories or AWS's own errors, and a `Fail` state's `Error` is a category.
  - *Why:* names are compared as text, so a misspelt one, or a leaf's, silently never matches (`docs/adr/0003-per-context-error-categories-and-category-named-step-functions-errors.md`).
  - *Enforced:* `//:check-state-machines` in `check` and prek · fixture `planted/state-machine-unknown-error`
- **`stack-tofu-tests`** · Every stack has `tofu test` files under `tests/` using `mock_provider` and `command = plan`; they assert the security properties the stack exists for.
  - *Why:* properties are checked offline, without credentials.
  - *Enforced:* `//infra:test` · fixture `planted/iac-tofu-test-failing-assertion`
- **`module-readme-docs`** · Each module's `README.md` carries a terraform-docs section (inputs, outputs, resources) between its markers; run `mise run //infra:docs` after changing a module's interface.
  - *Why:* the README is the module's interface for humans, so it must match the code.
  - *Enforced:* `scripts/module-docs.sh --check` in `//infra:lint` · fixture `planted/iac-module-readme-stale`
- **`cost-guard-deny-policy`** · The cost guard denies a role by attaching the `bootstrap` stack's managed policy `<project>-<env>-cost-guard-deny-all` and marking it `CostGuardDenied=true`. Its role may attach or detach only that policy (`iam:PolicyARN` condition) and writes no policy text; the apply role is explicitly denied detaching it, changing or deleting it, and the mark. Never detach or delete them by hand: `cost-guard reset` releases them.
  - *Why:* `iam:PutRolePolicy` can write any policy, so a hijacked guard could grant a project role anything; an attach limited to one Deny policy can only deny.
  - *Enforced:* `bootstrap` `tofu test`, `//infra:validate-iam`
- **`wrap-third-party-modules`** · Third-party modules are wrapped in one of our modules and pinned to an exact version.
  - *Why:* the community modules don't cover our services, and a floating version changes infra silently.
  - *Enforced:* review
- **`iam-gate-on-bootstrap-plan`** · A PR that can change a deploy has every stack planned in CI with the read-only plan role, and the IAM Access Analyzer gate runs on each plan JSON: a planted `iam:PassRole`-on-`*` policy must be blocked first (self-test), then `ERROR`/`SECURITY_WARNING` findings fail, and `check-no-new-access` against `infra/policies/iam-reference.json` is advisory. The deploy on `main` runs the same gate on each stack before it applies it. A stack whose contract parameters aren't deployed yet isn't planned on the PR, which a notice says; the deploy gates it.
  - *Why:* an over-broad policy is caught before it exists, and a dead gate fails loudly instead of passing everything (#61).
  - *Enforced:* `//infra:validate-iam` in the `plan` and `apply` workflows, CI only (real AWS); not in `check`, see `gates-without-fixtures`
- **`plan-is-required-check`** · The plan is a required check on `main` (ruleset `.github/rulesets/main.json`, beside the `ci` checks). Both workflows run on every ready (non-draft) PR or push, and their `changes` job skips the AWS job unless `repo_checks.deploy_paths` says the change touches what a deploy builds or runs; a new input goes in its list. When `changes` can't answer, the AWS job runs (fail closed). Fork and Dependabot PRs skip the plan (no environment secrets); the apply on `main` reruns the gate.
  - *Why:* a required check must report on every PR, and a path-filtered workflow that never starts reports nothing, so non-infra PRs would wait forever; and a skipped required check passes, so a broken `changes` must not skip the plan.
  - *Enforced:* review; the ruleset is applied by `//infra:bootstrap:dev` stage 10
- **`deploy-in-order`** · `infra/scripts/deploy.sh` holds the one list of stacks in the order they read each other; CI plans all of them on a PR and applies all of them on `main`, then publishes the site. Each stack is planned only after the one before it is applied, and the first failure (a failed migration included) stops the rest.
  - *Why:* a stack planned early would be planned against values about to change, and new code must never meet an old schema.
  - *Enforced:* the script fails when its list isn't the folders in `stacks/`; repo-checks `test_deploy_script.py`
- **`ci-roles-never-read-data`** · The plan and apply roles get no `rds-data` action, no secret value and no object of the intake bucket or the lake, and can't delete what `prevent_destroy` keeps. Nor may they call a model or start an agent. Migrations run in the migrator Lambda and the Policy's indexing in the ingestion Lambda; the apply role invokes both. The apply role may also call the agent's Gateway, only because AWS requires that of whoever writes its Cedar policies; Cedar permits it no tool.
  - *Why:* CI runs code from every merged change, so its roles must not be a way to policyholders' data, and an agent answers from what it may read.
  - *Enforced:* `bootstrap` `tofu test` `ci_stack_policies`
- **`eval-roles-reach-no-claim`** · Only the agent's and the search Lambda's roles, which evals run under, may be assumed by the CI test role and the SSO admin role. Neither can reach a Claim, and no other outside caller may assume them.
  - *Why:* evals run code from a branch; see `docs/contexts/claims-handling/adr/0004-the-settlement-agent-has-no-access-to-claims.md`.
  - *Enforced:* review; `tofu test`: `claims-handling` `agent_gateway` and `evals`, and `python-lambda`, pin who may assume the two roles, and `bootstrap` `ci_roles` which roles the CI test role may assume
- **`iam-gate-blind-spots`** · The gate can't see two kinds of policy, so review them: a policy whose JSON is unknown at plan time (it references a resource created in the same plan), and every `aws_lambda_permission` (upstream builds its Resource as an ARN with no partition, region or account, so the vendored config leaves it out).
  - *Why:* the tool skips unknown values silently; a passing gate says nothing about them.
  - *Enforced:* review
- **`role-inline-policy-block`** · An inline role policy is its own `aws_iam_role_policy`, never an `inline_policy` block on `aws_iam_role`; the gate reads only the former.
  - *Why:* a plan fills a role's `inline_policy` with the deployed text, so checking it failed every fix until it was applied, and the CI apply reruns the gate first.
  - *Enforced:* `//infra:lint` (opa `role-inline-policy-block`) · fixture `planted/iac-role-inline-policy-block`
- **`iam-validator-pin`** · `tf-policy-validator` is pinned to an upstream commit (0.0.9 crashes on identity reference policies) and its config is vendored as `infra/policies/iam-validator.yaml` with its changes listed at the top. Move back to a PyPI pin with the first release after 0.0.9, and re-copy the config whenever the pin moves.
  - *Why:* the release on PyPI can't run our gate, and a stale config silently diverges from the tool.
  - *Enforced:* review
- **`finding-email-content`** · A Macie finding reaches `ops-alarm` through an EventBridge rule with an execution role and an input transformer that sends only its type, severity and object key. Only findings on redacted copies and policy findings on the intake bucket are sent.
  - *Why:* a finding also holds account, network and user details; and AWS supports no condition on EventBridge in a topic policy, so without the role any account's rule could publish.
  - *Enforced:* `claims-handling` `tofu test` `macie`
- **`alarms-email-only`** · An alarm notifies the `ops-alarm` topic and nothing else, treats missing data as healthy, and its description starts with the first thing to do. No alarm may notify `budget-alarm`.
  - *Why:* any message to `budget-alarm` fires the kill switch, which stops every function.
  - *Enforced:* `bootstrap` `tofu test` `ops_alarm` (that topic lets no alarm publish); `claims-handling` `tofu test` `observability`
- **`traced-by-default`** · `python-lambda` turns tracing on; only `cost-guard` sets `tracing = false`. State machines set `tracing_configuration`, API Gateway stages don't set `xray_tracing_enabled`.
  - *Why:* a run is one trace only when all of it is traced; API Gateway's own segment would hold the real URL.
  - *Enforced:* `tofu test` of `python-lambda`, `bootstrap` and `claims-handling`

## Cost

- **`spending-cap`** · The `bootstrap` stack keeps a monthly AWS Budget ($30), counting usage before credits and refunds, that emails at 50 % and 80 % actual and 100 % forecast, a Cost Anomaly Detection subscription by service, and at 100 % actual triggers `cost-guard`, which denies every project role except the deploy roles and itself, and then pauses Macie. No other role may change the Macie session, and `aws_macie2_account` ignores changes to `status`, so an apply never undoes a pause.
  - *Why:* a learning account has no other spend control, and budget data lags by hours, so the cap acts on its own; credits that cover the bill would otherwise hide the spend from it.
  - *Enforced:* `bootstrap` `tofu test` `spending_cap`

## Review-only rules

Rules no tool can check. `/code-review` holds every change to them.

### Security

- **`log-retention-30-days`** · CloudWatch log groups have a fixed 30-day retention; `python-lambda` takes no retention input.
  - *Why:* bounded exposure and bounded cost.
  - *Enforced:* review; `python-lambda` `tofu test`
- **`one-role-per-principal`** · One IAM role per Lambda, agent and state machine, defined in the concept module that owns the resource.
  - *Why:* least privilege per principal, reviewed next to what it grants.
  - *Enforced:* review
- **`policy-documents-only`** · IAM policies are written only as `aws_iam_policy_document`, with no AWS managed policies and logs access scoped to the function's own log group.
  - *Why:* managed policies grant far more than we need.
  - *Enforced:* review
- **`no-wildcard-actions`** · No `*` in IAM actions, except in `Deny` statements (a broader deny is safer) and in KMS key policies, where the key's own account-root statement takes `kms:*`; a `*` resource only where the service supports nothing narrower, with a comment saying why.
  - *Why:* wildcards hide privilege growth.
  - *Enforced:* review
- **`passrole-passed-to-service`** · Every `iam:PassRole` is constrained by `iam:PassedToService`; no permission boundaries.
  - *Why:* `PassRole` is a privilege-escalation path.
  - *Enforced:* review
- **`secrets-in-ssm`** · Secrets live in SSM `SecureString` (Secrets Manager only for the two Aurora logins: the RDS-managed master secret, and the `policy_kb` login, which OpenTofu creates empty and the migrator fills) and never in a `.tf` file, variable default or output.
  - *Why:* state files and plans are readable, and SSM standard tier costs $0.
  - *Enforced:* review
- **`aws-managed-keys`** · Encryption uses AWS-managed or AWS-owned keys unless a service or decision requires a customer-managed key. Current ones: the key of the two alarm topics (AWS Budgets and CloudWatch can't publish to a topic encrypted with `aws/sns`) and the state bucket's key.
  - *Why:* customer-managed keys cost money and add key-policy surface.
  - *Enforced:* review
- **`no-vpc`** · No VPC for Lambdas or agents; Aurora has no public endpoint and is reached only through the Data API.
  - *Why:* a NAT Gateway breaks the budget (`docs/adr/0005-no-vpc-aurora-through-the-data-api-only.md`).
  - *Enforced:* review

### Cost

- **`bounded-state-machines`** · Every Step Functions loop or `Map` state is bounded.
  - *Why:* budget data lags by hours, so the code must bound itself.
  - *Enforced:* review
