# Clean OpenTofu code structure: modules, stacks and conventions

Research for [Clean OpenTofu code structure: modules, stacks and conventions (#36)](https://github.com/hslev/aws-learning-journey/issues/36). It feeds the layout decision in [IaC layout: stacks, module boundaries and shared infra (#37)](https://github.com/hslev/aws-learning-journey/issues/37).
Researched 2026-12-17.

**Baseline** (from [Terraform or OpenTofu? (#27)](https://github.com/hslev/aws-learning-journey/issues/27)):
- OpenTofu 1.13.11, pinned via mise.
- `.tf` files only.
- `hashicorp/aws ~> 6.75`, plus `awscc` for prompt versions only.
- S3 backend with SSE-KMS and no client-side state encryption.

The service set comes from [Terraform / OpenTofu provider coverage for the service set (#10)](https://github.com/hslev/aws-learning-journey/issues/10). Lint and test tooling were researched separately on the branch `research/iac-lint-test-tooling` (#35).

**Primary sources, cited inline by tag:**

| Tag | Source |
|---|---|
| **[HC-style]** | HashiCorp, [Style guide](https://developer.hashicorp.com/terraform/language/style) |
| **[HC-modules]** | HashiCorp, [Creating modules](https://developer.hashicorp.com/terraform/language/modules/develop) |
| **[HC-compose]** | HashiCorp, [Module composition](https://developer.hashicorp.com/terraform/language/modules/develop/composition) |
| **[HC-remote]** | HashiCorp, [`terraform_remote_state`](https://developer.hashicorp.com/terraform/language/state/remote-state-data) |
| **[HC-ws]** | HashiCorp, [Workspaces](https://developer.hashicorp.com/terraform/cli/workspaces) |
| **[OT-remote]** | OpenTofu, [`terraform_remote_state`](https://opentofu.org/docs/language/state/remote-state-data/) |
| **[OT-ws]** | OpenTofu, [Workspaces](https://opentofu.org/docs/language/state/workspaces/) |
| **[OT-1.8]** … **[OT-1.13]** | OpenTofu "What's new" for [1.8](https://opentofu.org/docs/v1.8/intro/whats-new/), [1.9](https://opentofu.org/docs/v1.9/intro/whats-new/), [1.10](https://opentofu.org/docs/v1.10/intro/whats-new/), [1.11](https://opentofu.org/docs/v1.11/intro/whats-new/) and [1.12](https://opentofu.org/docs/v1.12/intro/whats-new/); for 1.13, the [v1.13.0 release notes](https://github.com/opentofu/opentofu/releases/tag/v1.13.0) and [blog post](https://opentofu.org/blog/opentofu-1-13-0) |
| **[AWS-PG]** | AWS Prescriptive Guidance, [Terraform AWS Provider best practices: code base structure](https://docs.aws.amazon.com/prescriptive-guidance/latest/terraform-aws-provider-best-practices/structure.html) |
| **[G-root]** | Google Cloud, [Root modules](https://docs.cloud.google.com/docs/terraform/best-practices/root-modules) |
| **[G-style]** | Google Cloud, [General style and structure](https://docs.cloud.google.com/docs/terraform/best-practices/general-style-structure) |
| **[G-reuse]** | Google Cloud, [Reusable modules](https://docs.cloud.google.com/docs/terraform/best-practices/reusable-modules) |
| **[G-xconf]** | Google Cloud, [Cross-configuration communication](https://docs.cloud.google.com/docs/terraform/best-practices/cross-config-communication) |
| **[G-vcs]** | Google Cloud, [Version control](https://docs.cloud.google.com/docs/terraform/best-practices/version-control) |
| **[TBP]** | terraform-best-practices.com: [Key concepts](https://www.terraform-best-practices.com/key-concepts), [Code structure](https://www.terraform-best-practices.com/code-structure), [Naming](https://www.terraform-best-practices.com/naming) |
| **[GW]** | Gruntwork, [How to manage Terraform state](https://www.gruntwork.io/blog/how-to-manage-terraform-state) and [infrastructure-live concepts](https://docs.gruntwork.io/2.0/docs/overview/concepts/infrastructure-live) |
| **[TG]** | Terragrunt, [Stacks](https://docs.terragrunt.com/features/stacks/) |
| **[TFLINT]** | [tflint-ruleset-terraform rules](https://github.com/terraform-linters/tflint-ruleset-terraform/blob/main/docs/rules/README.md), [tflint-ruleset-opa](https://github.com/terraform-linters/tflint-ruleset-opa) ([functions.md](https://github.com/terraform-linters/tflint-ruleset-opa/blob/main/docs/functions.md)), [tflint#2194](https://github.com/terraform-linters/tflint/issues/2194) |

## Answer in one screen

| Point | Recommended default |
|---|---|
| Module design | A module names an **architectural concept** and hides an invariant cluster. Examples: `python-lambda`, `agent-runtime`, `pgvector-knowledge-base`. No thin single-resource wrappers. Keep the tree flat: stacks call modules, modules never call modules. Inline resources in the stack when the deletion test says the module adds nothing. |
| Root modules / stacks | Several state-isolated stacks, each well under 100 resources: `bootstrap` (state bucket, OIDC), `foundation` (KMS, Cognito, shared event bus, observability, VPC if any), one per bounded context (`claims-handling`, `portfolio-analytics`). Split a context's stateful data tier into its own stack only if plans get slow or the blast radius worries you. |
| Cross-stack wiring | The producer stack publishes a typed contract to **SSM Parameter Store**. Consumers read it through a **data-only "contract" module** owned by the producer: typed outputs on one side, SSM as the seam. Don't use `terraform_remote_state` and don't look up resources by name or tag. |
| Environments | One directory per stack, not per env. `var.environment` comes from the mise `MISE_ENV` profile (`TF_VAR_environment`). The S3 backend `key` uses it through **OpenTofu early variable evaluation**. Add `envs/<env>.tfvars`, `allowed_account_ids` as the guard, and a per-env `TF_DATA_DIR`. No CLI workspaces. |
| Third-party modules | Hand-write by default: the Bedrock/AgentCore/BDA/LF services have no mature community modules. If you adopt a `terraform-aws-modules/*` module (Lambda packaging is the only strong candidate), pin it to an **exact version**, wrap it in our own module, and let Renovate propose upgrades. |
| File and naming conventions | AWS-PG/HashiCorp file set (`versions.tf`, `providers.tf` in roots only, `main.tf`, `variables.tf`, `outputs.tf`, `locals.tf`, then split by purpose); snake_case, `this`/`main`, singular names, no type in the name; `for_each` over `count`, `lifecycle { enabled }` for 0/1; typed `object()` inputs with `optional()` and `validation`; `moved`/`removed`/`import` blocks, never `tofu state` commands; `default_tags` in the provider. |
| Dependency rules | tflint `recommended` plus the opt-in naming, docs and structure rules. Enforce module-call direction with **tflint-ruleset-opa** (Rego over `terraform.module_calls` sources, `terraform_remote_state` bans, no `provider` blocks in modules). Directory layout supplies the rest. |
| Co-location | A central `infra/` tree (stacks named after the contexts + `modules/`) as one mise config root. Hybrid co-location (context stacks under each context package) is the main alternative for #37 to weigh. |

---

## 1. Module design: what a module boundary should be

**What the sources say**
- HashiCorp: "We do not recommend writing modules that are just thin wrappers around single other resource types." A good module "should raise the level of abstraction by describing a new concept in your architecture". If you can't find a name that differs from the main resource type, don't write the module. "Over-using modules can make your overall Terraform configuration harder to understand and maintain." [HC-modules]
- AWS PG says the same and offers a name test: if the best name is `s3-bucket`, use the resource directly, or design around the purpose (`log-archive`). "Size each module around one capability. A module for each resource type leaves callers to wire everything together, and a module that builds a whole application stack is hard to reuse and slow to plan." It also notes that each module "adds an interface to maintain, versions to manage, and one more place to look during an incident". [AWS-PG]
- On flat composition, HashiCorp: "we strongly recommend keeping the module tree flat, with only one level of child modules". Modules should "pass in their dependencies": the caller decides whether an object is created or looked up, so the module has no conditional-creation logic. [HC-compose] AWS PG agrees: "avoid going more than one or two levels deep … Have the root module wire nested modules together". [AWS-PG]
- HashiCorp describes **data-only modules**, which "do not describe any new infrastructure at all" and only retrieve existing infrastructure. [HC-compose]
- terraform-best-practices.com uses a three-tier vocabulary: resource module → infrastructure module → composition. It advises: "Keep resource modules as plain as possible". [TBP] That tiering tends to produce shallow resource modules. HashiCorp and AWS PG now explicitly reject single-resource wrappers, so the HashiCorp/AWS framing is the more current one.
- Module interface hygiene:
  - Shared modules "must not configure providers or backends". [G-reuse]
  - Every resource gets at least one output that references it, so callers get correct ordering. [G-reuse] [AWS-PG]
  - Outputs are built from resource attributes, not echoed input variables. [AWS-PG]
  - Expose a variable "only when callers have a concrete reason to change the value". Adding an optional variable later is non-breaking; removing one breaks callers. [AWS-PG]

**Applying the deep-module vocabulary** (codebase-design skill)
- A module's **interface** is its variables and outputs, plus everything a caller must know: required providers and aliases, ordering invariants such as "the KB can't be created before the pgvector schema exists" (#10), error modes, and plan-time unknowns.
- **Depth** means leverage per input. A `python-lambda` module that takes `{source_dir, handler, env, policy_json}` and hides packaging, the IAM role, a log group with retention, X-Ray/ADOT settings and alarms is deep. An `aws-lambda-function` module with 60 pass-through variables is shallow: its interface is as large as the resource.
- **Deletion test.** Delete the module and inline its body into the stack.
  - If complexity reappears at N call sites, the module earns its keep: N Lambdas each re-implementing role + log group + packaging.
  - If it reappears at one site only, the module still earns its place when it hides a real invariant cluster (locality). `pgvector-knowledge-base` hides the Aurora cluster + `terraform_data` schema bootstrap + KB + data source ordering.
  - Otherwise, inline the resources in the stack, grouped by concern in a file.
- **"One adapter = hypothetical seam."** Don't add variables "for flexibility" that nothing varies today. The AWS PG rule says the same, and lets you add them later without breaking anything.
- **Interface = test surface.** `tofu test` with `mock_provider` exercises a module through its variables and outputs, so a deep module is cheap to test (tooling is on branch `research/iac-lint-test-tooling`).

**Candidate deep modules for this service set** (illustrative, not decided)
- `python-lambda`: function, role, log group, packaging.
- `agent-runtime`: AgentCore Runtime, endpoint, workload identity, memory wiring.
- `mcp-gateway`: AgentCore Gateway, Lambda targets, Cedar policy engine.
- `pgvector-knowledge-base`: Aurora Serverless v2 + Data API, schema bootstrap, KB, data source.
- `guarded-prompt`: Guardrail + version, prompt + `awscc` prompt version.
- `iceberg-table-with-filters`: Glue Iceberg table + LF data cell filters + permissions.

## 2. Root modules / stacks

**What the sources say**
- Keep state small. Google: "Don't include more than 100 resources (and ideally only a few dozen) in a single state", because every resource is refreshed on every run. [G-root] terraform-best-practices.com: "It is easier and faster to work with a smaller number of resources" and "A blast radius … is smaller with fewer resources". [TBP]
- HashiCorp: "create separate Terraform configurations that correspond to architectural boundaries within the system". [HC-ws]
- Gruntwork recommends separate folders and states per environment **and per component**: `vpc`, `services`, `data-storage`, plus `global` for cross-env resources. [GW] Terragrunt's "stacks" group small state "units" and are pitched to "control the blast radius of changes". [TG]
- Terragrunt adds a second tool and its own HCL dialect. For a solo project, plain root directories driven by mise tasks give the same state isolation.

**Options for this repo**

| Split | Pros | Cons |
|---|---|---|
| A. One root module | Simplest; plan-time references everywhere | The #10 service set is roughly 100–200 resources: slow plans, one blast radius, and Aurora/KMS/Cognito sit in every apply |
| B. By bounded context + foundation (recommended) | Mirrors `GLOSSARY-MAP.md`, so an agent working on one context touches one stack; foundation changes rarely | Needs a cross-stack wiring mechanism (§3) and an apply order (foundation → contexts) |
| C. B plus a lifecycle split per context (`*-data` stateful vs `*-app` stateless) | Smallest blast radius around Aurora, S3 data and Iceberg; app applies are fast and safe to iterate | Doubles the stack count; more contracts. Defer until a context stack nears ~80 resources or plans feel slow |
| D. Per service (Terragrunt-style units) | Maximum isolation | Many tiny states and wiring overhead; poor fit for ~9 h/week |

**Placement of shared infra (option B)**
- **`bootstrap`** (applied once, rarely touched):
  - state bucket + its KMS key
  - GitHub OIDC provider + deploy role
  - The map puts remote-state setup "built directly in the epic". This only names where it lives.
- **`foundation`**:
  - KMS CMKs other stacks use
  - Cognito user pool, groups, pre-token V2 trigger, Identity Pool
  - the shared EventBridge bus that carries `ClaimSettled` across contexts
  - Bedrock model invocation logging + X-Ray Transaction Search (account-level singletons)
  - CloudWatch log-archive bucket
  - VPC, only if one is needed (Aurora always lives in a VPC; the Data API removes the need for Lambdas in it)
- **`claims-handling`**: BDA, Guardrails, prompts, AgentCore, Step Functions, API Gateway REST streaming, Aurora + KB, Macie job.
- **`portfolio-analytics`**: Glue/Iceberg, Lake Formation filters, Athena, scheduler, dashboard.
- **Open for #37:**
  - Does the VPC + Aurora belong to `foundation` or to `claims-handling`? Is Cognito foundation-level or owned by the frontend/API stack?
  - Is there a separate `web`/frontend hosting stack?
  - Do the Pre-Token-Generation Lambda and its code live with `foundation`?

## 3. Cross-stack wiring

**What the sources say**
- HashiCorp and OpenTofu on `terraform_remote_state`: it "only exposes output values, its user must have access to the entire state snapshot, which often includes some sensitive information". They recommend "explicitly publishing data for external consumption to a separate location instead of accessing it via remote state", so that shared data and state snapshots get different access controls. The OpenTofu doc lists `aws_ssm_parameter` (resource + data source) as such a pair. [HC-remote] [OT-remote]
- Google still calls remote state "the recommended way" between configurations. It also says: "Don't use data sources to query resources that are managed by another Terraform configuration. Doing so can create implicit dependencies on resource names and structures." [G-xconf]
- terraform-best-practices.com treats `terraform_remote_state` as "glue" between compositions. [TBP]

**Options**

| Mechanism | Dependency graph | Coupling | Security | Notes |
|---|---|---|---|---|
| `terraform_remote_state` | Explicit, but consumer → producer's *state* | Producer's output names; consumer needs the bucket path | Read on the whole state object | Zero extra resources; typed values; Google-endorsed |
| SSM Parameter Store pair | Explicit; consumer → a named parameter path | Only the published paths | IAM can scope `ssm:GetParameter*` to `/<project>/<env>/<producer>/*`; state bucket stays CI-only | Values are strings (≤ 4 KB standard tier), so `jsonencode` objects; runtime code can read the same parameters |
| Data-source lookup by name/tag | Implicit | Producer's naming scheme | Fine | Google advises against it for TF-managed resources |
| Wrapper passes outputs (Terragrunt `dependency`, or a mise task piping `tofu output -json` into tfvars) | Explicit in the wrapper, invisible in HCL | Wrapper scripts | Wrapper needs state read | Adds a tool or script; agents must read two languages |

**Recommended default: SSM contract + data-only contract module**
- The producer stack writes a small, deliberate set of `aws_ssm_parameter` resources under `/<project>/<env>/<stack>/…`. Examples: `event_bus_arn`, `kms_key_arns`, `user_pool_id`.
- Next to it lives a **data-only module** `modules/<stack>-contract`. It reads those parameters, `jsondecode`s them, and exposes **typed outputs**. Consumers call `module "foundation" { source = "../../modules/foundation-contract" ; environment = var.environment }`.
- In deep-module terms: the contract module is the producer's **interface**, SSM is the **seam**, and consumers never learn parameter paths. Renaming a path is a one-file change (locality). The contract's outputs are the only thing tests need to mock.
- Writer and reader live in one place, so tflint-ruleset-opa can enforce "only the `foundation` stack may write under `/…/foundation/`" and "stacks consume other stacks only via `*-contract` modules" (§7).
- Trade-off: a stale contract. If the producer changes a value, consumers must re-apply. A mise task `infra:apply-all` that applies in dependency order (bootstrap → foundation → contexts) covers this.

## 4. Environments

**What the sources say**
- On workspaces:
  - HashiCorp and OpenTofu: "Workspaces are not appropriate for system decomposition or deployments requiring separate credentials and access controls" because all workspaces share one backend. [HC-ws] [OT-ws]
  - Gruntwork: workspaces "are not a suitable mechanism for isolating one environment from another". They are also invisible in code, which makes wrong-environment deploys easier. [GW]
  - Google: "Use only the default workspace." [G-root]
- Directory per env with its own backend, each calling shared modules: HashiCorp (without HCP) [HC-style], Google's `environments/{dev,qa,prod}` [G-root], Gruntwork [GW].
- AWS PG's root-module layout keeps one root with `envs/<env>/terraform.tfvars`, and shared values in a root `terraform.tfvars`. [AWS-PG]
- **OpenTofu early evaluation** (1.8+):
  - Variables and locals can be used in the `backend` block, module `source`/`version` and encryption config, as long as they don't depend on resources, data sources or module outputs. `tofu init` reads `.tfvars` and `-var` and prompts for missing values (1.9+).
  - Sensitive values are not allowed there. [OT-1.8] [OT-1.9]
  - tflint (Terraform-parser based, "no plans to support OpenTofu") can report a variable used *only* in `backend` as unused. [TFLINT: #2194] Using `var.environment` in tags and names as well avoids this.
- Since 1.10, `use_lockfile = true` gives native S3 locking with no DynamoDB table. [OT-1.10]

**Options for a solo project with a sandbox account (and maybe a later demo/prod)**

| Option | Fit |
|---|---|
| Dir per env per stack (`stacks/claims-handling/envs/sandbox/main.tf` calling `../../modules/...`) | Strongest isolation and most explicit. Duplicates a thin root per env; with one env today it is pure ceremony |
| CLI workspaces | Cheap, but rejected by every source for env isolation; invisible env |
| One dir per stack + `envs/<env>.tfvars` + partial backend (`-backend-config=envs/<env>.s3.tfbackend`) | Tool-neutral (tflint-safe); env chosen by flags that must stay consistent |
| One dir per stack + `var.environment` in the backend `key` via early evaluation (recommended) | One source of truth for the env, which feeds the backend key, names, tags and tfvars selection. OpenTofu-only (accepted in #27) |

**Recommended default**
- `MISE_ENV=sandbox` (per-package env profiles from #21) sets `TF_VAR_environment=sandbox` and `TF_DATA_DIR=.terraform/sandbox`. The per-env data dir avoids `init -reconfigure` when switching.
- Backend block: `key = "${var.project}/${var.environment}/claims-handling.tfstate"` and `use_lockfile = true`.
- `envs/sandbox.tfvars` holds the env-specific sizing.
- The provider sets `allowed_account_ids = [var.account_id]`, so a wrong-account run aborts before any change. [AWS-PG]
- Adding `prod` later means a new tfvars file + mise profile, with no new directories. If prod ever needs separate approval or credentials, move to separate accounts: the `allowed_account_ids` guard already assumes that.

## 5. Third-party modules

**What the sources say**
- AWS PG:
  - Use local paths for repo-internal modules.
  - Pin public-registry modules to an **exact** version (e.g. `8.12.0`) and change it deliberately after review. "The publisher controls what a version number points to, and the dependency lock file covers providers, not modules."
  - Alternatively, pin a Git source to a full commit SHA.
  - Watch high-impact defaults, e.g. set `trigger_on_package_timestamp = false` in `terraform-aws-modules/lambda/aws`. [AWS-PG]
- HashiCorp: pin module versions [HC-style]. Google: pin to a major version [G-reuse]. AWS PG is stricter, and the stricter rule fits a production-grade bar.
- tflint `terraform_module_version` and `terraform_module_pinned_source` are in the `recommended` preset. [TFLINT]

**Fit for this service set** (GitHub metadata, 2026-12-17)

| Repo | Status |
|---|---|
| `terraform-aws-modules/terraform-aws-lambda` | v8.13.4, ~1k stars, Apache-2.0, pushed 2026-12-07 |
| `terraform-aws-modules`: `-step-functions`, `-eventbridge`, `-s3-bucket`, `-kms`, `-rds-aurora`, `-iam` | Active |
| `terraform-aws-modules/terraform-aws-appconfig` | Last push 2025-10 |
| `terraform-aws-modules` API Gateway | v2 (HTTP) module only; no REST module, so it can't do REST response streaming |
| `terraform-aws-modules` Cognito | No module |
| Bedrock, AgentCore, BDA, Lake Formation filters | Nothing from `terraform-aws-modules` |
| `aws-ia/terraform-aws-agentcore` | Exists (pushed 2026-10) |
| `aws-ia/terraform-aws-bedrock` | Last push 2025-12 |

The provider resources themselves still churn every release (#10), so a community wrapper adds a second moving version.

**Recommended default**
- Hand-write modules.
- A `terraform-aws-modules` module is acceptable only inside one of our own deep modules (callers never see its ~100-variable interface), at an exact version, with Renovate proposing bumps.
- The one candidate worth weighing is `terraform-aws-modules/lambda` for its packaging logic, inside `python-lambda`. Writing our own packaging is roughly 1–2 h with `archive_file` or a uv build task; the community module is ~100 inputs of surface.
- No `aws-ia` modules yet.

## 6. File and naming conventions

Each rule below has its source and is a candidate for `CODING_STANDARDS.md`.

**Files**
- `versions.tf` (`terraform { required_version, required_providers, backend }`).
- `providers.tf`, in roots only.
- `main.tf`, `variables.tf`, `outputs.tf`, `locals.tf`.
- When `main.tf` gets hard to review, split by purpose (`iam.tf`, `api.tf`), not one file per AWS service. [AWS-PG] [HC-style] [G-style]
- Put data sources next to their consumer. [G-style] [AWS-PG]
- `tests/*.tftest.hcl`.
- Committed `.terraform.lock.hcl` in roots only. [AWS-PG]
- `scripts/` holds what Terraform runs (the pgvector bootstrap); `helpers/` holds manual one-offs. [AWS-PG]

**Version constraints**
- Child modules use `>=`; roots use `~>`. [AWS-PG] This matches the #27 pins.

**Names**
- snake_case for every identifier. [HC-style] [AWS-PG] [TBP]
- Use `this`/`main` for the only resource of its type. [AWS-PG] [TBP] [G-style]
- Singular names; don't repeat the resource type. [HC-style] [G-style]
- Put units in numeric names (`retention_days`, `memory_mb`). [G-style] [AWS-PG]
- Use positive boolean names (`enable_…`). [G-style]
- Plural for list/map variables. [TBP]
- AWS `name` arguments come from one local, `"${var.project}-${var.environment}-${local.stack}-<purpose>"`.

**Argument order**
- `count`/`for_each` first, `tags` last. [TBP]
- Variable keys in the order `description`, `type`, `default`, `validation`. [TBP]
- Sort variables and outputs alphabetically. [HC-style]

**`for_each` vs `count`**
- HashiCorp: use `count` for near-identical resources or conditional creation, and `for_each` when values differ. [HC-style]
- Use stable string-keyed `for_each`, so that removing an item doesn't shift indices.
- For 0/1 instances, use OpenTofu 1.11's `lifecycle { enabled = … }` instead of `count = var.x ? 1 : 0`. Its addresses carry no `[0]`. [OT-1.11]
- Keep meta-arguments sparse. [HC-style]

**Variables**
- Every variable gets a `type` and a `description`. [HC-style] [AWS-PG]
- Prefer one typed `object({...})` with `optional(attr, default)` over many scalars: a smaller interface means a deeper module.
- Add `validation` blocks for invariants.
- Set `nullable = false` on required inputs. [AWS-PG]
- Use `sensitive`/`ephemeral` for secrets (ephemeral vars and outputs since 1.11). [OT-1.11] Secrets otherwise come from `manage_master_user_password`, as decided in #27.
- Don't pass outputs through as inputs. [G-style]

**Refactoring**
- Use `moved`, `removed` and `import` blocks, never `tofu state mv/rm`, because blocks go through review and `plan`. [AWS-PG]
- OpenTofu 1.10 `moved` can change resource *type* (e.g. `null_resource` → `terraform_data`). [OT-1.10]
- 1.12 adds `lifecycle { destroy = false }`. [OT-1.12]

**Safety**
- Stateful resources get `deletion_protection` and `prevent_destroy`. [G-style]
- `prevent_destroy` can reference variables since OpenTofu 1.12 (e.g. off in sandbox). [OT-1.12]

**Attachment resources**
- Prefer the separate attachment resources: `aws_vpc_security_group_ingress_rule`, `aws_iam_role_policy_attachment` and the `aws_s3_bucket_*` sub-resources. [AWS-PG]

**Tags**
- Set `default_tags` in the provider: `Project`, `Environment`, `BoundedContext`, `Stack`, `ManagedBy=opentofu`, `Repo`.
- Set only `Name` per resource. [AWS-PG]
- tflint-ruleset-aws `aws_provider_missing_default_tags` enforces this (see #35).

**Avoid**
- `.tofu` files (#27).
- Experimental OpenTofu 1.13 features: Symbol Libraries, built-in linting, and `assume*` hints except to unblock a plan. [OT-1.13]

## 7. Dependency rules for IaC

**Can module dependency direction be enforced like dependency-cruiser/import-linter? Yes, partly.**

- **Structurally** (free):
  - Root modules can't reference each other's resources at all. The only cross-stack edge is the explicit contract-module call (§3).
  - A flat tree (stacks → modules, never module → module) makes "who depends on whom" a grep of `source =` lines.
- **tflint core rules** [TFLINT]:
  - `recommended` covers typed variables, unused declarations, `required_providers`/`required_version`, and pinned or versioned module sources.
  - Opt-in: `terraform_naming_convention`, `terraform_documented_variables`/`_outputs`, `terraform_standard_module_structure` (checks the `main/variables/outputs.tf` layout).
- **tflint-ruleset-opa** (v0.12.0, 2026-10-25; README: "experimental … frequent breaking changes"):
  - Rego rules over `terraform.module_calls(...)` with `source`, plus `terraform.resources(...)` and `decl_range.filename`.
  - That is enough to express import-linter-style contracts:
    - files under `infra/modules/**` contain no `module` blocks (flat tree) and no `provider` blocks
    - a stack may call `../../modules/<x>` and `*-contract` modules only for stacks listed as its upstream (e.g. `portfolio-analytics` → `foundation-contract` only, never `claims-handling-contract`; context independence)
    - no `terraform_remote_state` data source
    - `aws_ssm_parameter` writes only under the stack's own path prefix
  - Runs inside the existing tflint invocation, so no new tool.
  - Pin the plugin version in `.tflint.hcl`.
- **Fallback if the OPA plugin's churn bites:** a 20-line script in a mise task that parses `source = "…"` lines (or `tofu show -json <planfile>`, under `configuration.root_module.module_calls`) and checks an allowlist.
- **Not recommended:**
  - OpenTofu 1.13's built-in linting is an experiment with only example rules. [OT-1.13]
  - Custom Go tflint plugins are overkill for one repo.
  - `hashicorp/terraform-config-inspect` is "feature-complete" and Terraform-only.

## 8. Co-location: central `infra/` vs next to the service code

**What the sources say**
- Google: "put resources for each application and project in their own Terraform directories", and keep all of one service's code under one directory. [G-root] It frames repo splits around team and approval boundaries ("configurations with different approval and management requirements are separated"). [G-vcs] With a solo developer, there is one team and one approval path.
- Gruntwork separates `modules` (blueprints) from `live` (usage) so that environments can run different module versions. [GW] Here, local modules are versioned with the repo, so that need doesn't arise.
- HashiCorp: local child modules go in `./modules/<name>`. [HC-style]

**Options**

| Layout | Agent-navigability | Tooling | Fit |
|---|---|---|---|
| Central `infra/` with `stacks/{bootstrap,foundation,claims-handling,portfolio-analytics}` + `modules/` (recommended) | One place for all IaC; stack names mirror contexts; one `infra/AGENTS.md` | One `.tflint.hcl`, one mise config root, one set of prek hooks; cross-context modules (`python-lambda`) have an obvious home | Best when IaC conventions matter more than per-feature locality |
| Co-located: `contexts/claims-handling/infra/` per context, `infra/` for foundation + shared modules | A feature change (code + infra) stays in one subtree, and mise `--affected` maps naturally | Two to three IaC roots share tflint config via a parent; shared modules sit outside the context, so modules point "up" (`../../../infra/modules`) | Good if contexts gain separate deploy cadences; dependency-cruiser-style rules must then span languages |
| Per-service co-location (each Lambda package owns its IaC) | High locality | Many tiny roots or modules; cross-service resources (Step Functions, AgentCore Gateway) have no natural owner | Poor fit |

**Recommended default**
- Central `infra/`. Lambda and agent artifacts are built by their uv/bun packages, and stacks reference the build output by path (`../../../contexts/claims-handling/...`) or by S3 artifact.
- Bounded-context identity is kept in IaC through stack names, the `BoundedContext` tag and the OPA independence rule.

Illustrative tree:

```
infra/
  AGENTS.md            # how to plan/apply, stack order, contract rule
  mise.toml            # tasks: infra:fmt, infra:lint, infra:plan -- <stack>, infra:apply-all
  .tflint.hcl  policies/*.rego
  modules/             # flat; no module calls inside
    python-lambda/  agent-runtime/  pgvector-knowledge-base/  ...
    foundation-contract/  claims-handling-contract/   # data-only, typed outputs over SSM
  stacks/
    bootstrap/  foundation/  claims-handling/  portfolio-analytics/
      versions.tf providers.tf main.tf <purpose>.tf variables.tf outputs.tf locals.tf
      envs/sandbox.tfvars   tests/   .terraform.lock.hcl
```

## Options #37 should weigh

1. **Stack split:** B (foundation + per-context) vs C (also split stateful data per context) now, or C deferred.
2. **Ownership of borderline resources:** VPC + Aurora, Cognito, the shared EventBridge bus, Bedrock account-level logging. Do they go in `foundation` or a context?
3. **Wiring:** SSM + contract modules (recommended) vs `terraform_remote_state` (simpler, Google-endorsed, but needs state read access).
4. **Environments:** early-evaluated backend key (OpenTofu-only, one source of truth) vs partial backend files (tool-neutral).
5. **`terraform-aws-modules/lambda`:** adopt it inside `python-lambda`, or hand-roll the packaging.
6. **Enforcement:** tflint-ruleset-opa (experimental plugin) vs a small allowlist script.
7. **Placement:** central `infra/` vs hybrid co-location under each context.
