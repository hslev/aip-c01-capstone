# Developer onboarding

This guide is for a developer who knows git and a terminal but is new to this repo's toolchain. It covers how to set up your machine and how the pipelines work. Coding agents start from [AGENTS.md](AGENTS.md), which sends them here only when they change setup or CI. For what the system is and how the repo is laid out, start with the [README](README.md).

This file doesn't repeat anything that already has a home elsewhere:

- The rules every change is held to: [CODING_STANDARDS.md](CODING_STANDARDS.md), plus the one in each area you touch.
- Domain language: [GLOSSARY-MAP.md](GLOSSARY-MAP.md).
- Why things are the way they are: the [ADRs](docs/adr/).
- Issues, labels and milestones: [docs/agents/issue-tracker.md](docs/agents/issue-tracker.md) and [docs/agents/triage-labels.md](docs/agents/triage-labels.md). They're written for agents, and humans follow the same process.

## The toolchain

Every tool is pinned to an exact version, so your laptop, CI and your editor all run the same versions. The versions live in [mise.toml](mise.toml) (binaries) and [uv.lock](uv.lock) (Ruff and ty). Floci's container images are pinned by digest in [compose.floci.yaml](compose.floci.yaml). This file never copies a version number.

| Tool | Its job here |
| --- | --- |
| [mise](https://mise.jdx.dev/) | Installs every other tool at its pinned version and runs every task (`mise run <task>`). It replaces Makefiles, `nvm`, `pyenv` and the like. |
| [uv](https://docs.astral.sh/uv/) | The Python package manager. One workspace holds every backend package, and `uv.lock` pins every dependency. |
| [bun](https://bun.sh/docs) | The JavaScript runtime and package manager for `frontend/`. One workspace, pinned by `bun.lock`. |
| [OpenTofu](https://opentofu.org/docs/) | The open-source Terraform fork. Every AWS resource is defined in `infra/`. |
| [prek](https://github.com/j178/prek) | Runs Git pre-commit hooks: the fast subset of the gates, on staged files only. |
| [fnox](https://fnox.jdx.dev/) | Local secrets. It hands a secret to the one mise task that asks for it, and never puts it in a file or a shell export. |
| [Git LFS](https://git-lfs.com/) | Keeps big files out of Git history: a commit holds a small pointer, and the file itself sits in GitHub's LFS storage. The [Golden Set](#the-golden-set)'s PDFs are there. |
| [Floci](https://floci.io/) | A local AWS emulator (like LocalStack), used by the `integration` test tier. |
| [Ruff](https://docs.astral.sh/ruff/), [ty](https://docs.astral.sh/ty/) | Python lint/format and type checking. |
| [Betterleaks](https://github.com/betterleaks/betterleaks), [zizmor](https://docs.zizmor.sh/), [Trivy](https://trivy.dev/), [tflint](https://github.com/terraform-linters/tflint), [osv-scanner](https://google.github.io/osv-scanner/) | Security and IaC gates: secrets, workflow injection, misconfigurations, Terraform lint, vulnerable dependencies. |

Why one task runner for everything? Each package answers to the same task names (`fmt`, `lint`, `typecheck`, `test`, `check`). That lets mise run only the packages your change affects, the same way on your machine and in CI. To see every task, run `mise tasks ls --all`.

## Setup

The setup has three levels. Climb only as far as your work needs: most changes need only level 1.

The repo supports **macOS and Linux**. On Windows, use WSL. Native Windows isn't supported.

### Level 1: offline gates

**What it unlocks:** running every offline gate (lint, types, unit tests, IaC checks, security scans), the same gates CI runs on your PR.
**What it needs:** git, and [mise installed and activated in your shell](https://mise.jdx.dev/getting-started.html).

```sh
git clone https://github.com/hslev/aip-c01-capstone.git
cd aip-c01-capstone
mise trust                          # allow this repo's mise.toml files to run
mise install                        # every pinned tool
prek install                        # the pre-commit hooks
mise run lfs:setup                  # Git LFS, beside any hooks already there
mise run //frontend/web:e2e:browsers  # Playwright's Chromium, for the e2e journeys `check` runs
mise run check                      # every offline gate; a first run takes a while
```

Activating mise matters. When mise is activated, its pinned tools come before anything installed system-wide, and it creates and activates the Python venv for you. If a command complains that `uv` is the wrong version, your shell isn't using mise's environment. Run `mise x -- <command>` or activate mise.

Don't run a plain `git lfs install` here. Git allows one file per hook, dotagents may already own `post-merge`, and LFS then refuses to add its own. `mise run lfs:setup` sets the LFS filter for this clone and appends LFS's line to each of its four hooks (`pre-push`, `post-checkout`, `post-commit`, `post-merge`), so both tools run. It's safe to run again, for example if another tool rewrites a hook.

You need the setup before you change an LFS file or push one. No gate needs the file's content, so a clone that holds only the pointer passes `check`. To get the real golden documents, which the cloud tests and evals upload:

```sh
git lfs pull --include="backend/tooling/evals/golden/**"
```

If you had Git LFS installed before you cloned, the clone already downloaded them.

For day-to-day work, run only what your change affects:

```sh
mise run --affected //...:check
```

The planted-violation fixtures in [backend/tooling/repo-checks/planted/](backend/tooling/repo-checks/planted/) prove that each gate can fail. If you think a gate's rule is wrong, change the rule and its fixture together.

Optional: if you use a coding agent, install the agent skills pinned in `agents.toml` with `dotagents --project install`.

#### The web app on your machine

The web app runs without AWS: in the `local` environment its sign-in and its APIs are fakes with sample data, which start afresh on every reload.

```sh
mise run //frontend/web:install
cd frontend/web && bunx --no-install vite     # http://localhost:5173
```

A fresh tab is signed in as "Developer", a developer login with no staff role. So **My Claims says that only Adjusters can work on Claims: that's not a bug.** To see Claims, open the Dev Panel (the button at the bottom right), and choose a Persona, such as "Adjuster (FL)", in its first section. The tab reloads at the same address as that Persona, and the fakes allow, hide and refuse what its role should see. The two Adjusters have different sample Claims.

- Each tab keeps its own Persona, also over a refresh, so you can compare two of them side by side.
- With the panel closed, its button and the tab's title still name the Persona. The button's colour is the role's, which the info button in the section explains.
- "Myself (Developer)" in the same list, or **Sign out**, takes you back to "Developer".
- It is an imitation: it proves nothing about the real APIs. The deployed `dev` site can do it [with real test users](#switch-persona-on-the-deployed-site).

The Personas are defined in [personas.json](frontend/web/src/shared/persona/personas.json) and nowhere else: `staff-users` reads it through a symlink, and the [`dev-tools` stack](#the-dev-tools-stack) reads it too. What a role may do in a feature is up to that feature's fake, which gets the `caller` (see [fake-claims-api.ts](frontend/web/src/claims/api/fake-claims-api.ts)).

### Level 2: local AWS (Floci)

**What it unlocks:** the `integration` test tier, which runs adapters against an emulated AWS instead of moto.
**What it needs:** a Docker-compatible runtime with Docker Compose. Any one works. The maintainer uses [Colima](https://github.com/abiosoft/colima). [OrbStack](https://orbstack.dev/) and Docker Desktop work too.

With Colima on macOS:

```sh
brew install colima docker docker-compose
colima start
```

Homebrew's `docker-compose` needs one line of Docker CLI config before `docker compose` finds it; see the formula's caveats (`brew info docker-compose`).

Then:

```sh
mise run test:integration                     # each test worker starts its own Floci container
mise run --affected //...:test:integration    # only what your change affects
```

Packages run side by side, and each one starts several containers. In a small Docker VM (Colima's default is 2 GB) that runs out of memory: Floci is killed and tests fail with `Connection reset by peer`. Then run one package at a time with `mise run --jobs 1 --affected //...:test:integration`.

To reuse one Floci across runs instead of starting fresh containers each time:

```sh
mise run floci:up                             # starts it on :4566
export FLOCI_ENDPOINT=http://127.0.0.1:4566
mise run test:integration
mise run floci:down
```

The images are pinned by digest in [compose.floci.yaml](compose.floci.yaml). Tests get dummy AWS credentials from the root [conftest.py](conftest.py), and fnox's `plain` profile ([fnox.toml](fnox.toml)) is where dummy values for tasks go. No task needs a secret yet. No real secret is involved at this level.

If Testcontainers can't find Docker under Colima, point it at Colima's socket: `export DOCKER_HOST="unix://$HOME/.colima/default/docker.sock"`. The root `conftest.py` already handles the separate socket path that Testcontainers' reaper (Ryuk) needs inside the VM.

### Level 3: the real AWS account

**What it unlocks:** planning and applying `infra/` by hand, and the `cloud` test tier.
**What it needs:** access to the dev AWS account through IAM Identity Center (SSO), and the [AWS CLI](https://docs.aws.amazon.com/cli/). Today that means the maintainer. You don't need this level to contribute: CI plans every PR that changes a deploy, and deploys `main`.

First time only: run the bootstrap runbook. It's an interactive wizard that resumes from wherever it stopped:

```sh
mise run //infra:bootstrap:dev
```

It applies the `bootstrap` stack, moves its state into the S3 bucket it just created, checks that the budget alerts and the kill switch work, and wires up GitHub (see [One-time wiring](#one-time-wiring)). It also writes your personal values into the gitignored `infra/.env.dev.local` and `infra/mise.dev.local.toml`.

After that, the day-to-day commands are:

```sh
aws sso login
MISE_ENV=dev mise run //infra:plan          # writes stacks/bootstrap/plan.tfplan + plan.json
MISE_ENV=dev mise run //infra:validate-iam  # IAM Access Analyzer gate on that plan
MISE_ENV=dev mise run //infra:apply         # applies that saved plan: runbook and emergencies only
mise run test:cloud                         # cloud tests against the deployed dev stack
```

`MISE_ENV=dev` layers [infra/mise.dev.toml](infra/mise.dev.toml) on top: the dev state key, plus fnox's `aws-ps` profile, which reads secrets from the account's SSM Parameter Store. Applying by hand is for the runbook, for a new account and for emergencies: normally every stack reaches AWS only through the [`apply` workflow](#applyyml-deploy-from-main). `mise run test:cloud` includes the kill-switch test, which denies every project role for a while, so run a single package's `test:cloud` if that's all you need.

#### The first deploy of an account

CI can do everything here except the first step and the users. `bootstrap` creates the roles CI works with, so someone with SSO applies it first (`mise run //infra:bootstrap:dev`). After that, either let the `apply` workflow run, or do the same from your machine with `MISE_ENV=dev mise run //infra:deploy`, or stack by stack as below.

`plan` and `apply` take a stack name. The order is `foundation` (Cognito), `claims-handling` (the database and the API), then `web` (CloudFront), because each reads what the ones before it published. `portfolio-analytics` and `dev-tools` go before `web` too, and have their own sections: [the NFIP data](#the-nfip-data) and [the dev-tools stack](#the-dev-tools-stack). `foundation` also needs something back from `web`: Cognito sends users back only to an origin it knows. So the first time, `foundation` is applied twice:

```sh
export MISE_ENV=dev
mise run //infra:plan foundation && mise run //infra:apply foundation
mise run //infra:plan claims-handling && mise run //infra:validate-iam stacks/claims-handling/plan.json && mise run //infra:apply claims-handling
mise run //infra:plan dev-tools && mise run //infra:validate-iam stacks/dev-tools/plan.json && mise run //infra:apply dev-tools
mise run //infra:plan web && mise run //infra:validate-iam stacks/web/plan.json && mise run //infra:apply web
mise run //infra:web:publish                 # builds the app, uploads it, prints the site's URL
# Put that URL into web_origins in infra/stacks/foundation/envs/dev.tfvars and commit it, then:
mise run //infra:plan foundation && mise run //infra:apply foundation
```

Read each plan before you apply it. In CI the second `foundation` apply is a pull request: the first deploy ends with a warning that names the value for `web_origins`, and the sign-in test stays red until that PR is merged.

`plan claims-handling` builds the Lambda zips first, and applying it runs the database migrations before the code that needs them. A migration that fails stops the apply, with the old code still serving. The database pauses when nobody uses it, so the first request after a break answers `503` for about 15 seconds; the web app retries by itself.

Nobody can sign themselves up. Create users with a role and a Region (a two-letter code); running it again changes them:

```sh
mise run //infra:users:create --username ada --email ada@example.com --name "Ada Adjuster" --role adjuster --region TX
mise run //infra:users:resend-invitation --username ada   # a new temporary password, if ada never signed in
mise run //infra:users:evals-adjuster        # the user that cloud tests and evals sign in as
mise run //infra:users:cloud-test-users      # a second Adjuster, an Analyst and a developer, for the tests of who may do what
mise run //infra:users:personas              # one test user per Persona, only in dev
mise run //backend/tooling/staff-users:test:cloud
mise run //backend/claims-handling/api:test:cloud   # opens Claims by form and by upload through the site, listens on its WebSocket, and leaves the Claims there
mise run //frontend/web:test:cloud           # signs in to the site in a real browser, as the Analyst and as a developer who switches Persona
```

Cognito emails a user made with `users:create` a temporary password, which they replace the first time they sign in. The email may land in spam, and the password works for 7 days. **Until that first sign-in, Forgot password doesn't work:** the page says that it sent a code, to an address that may look wrong, and no code ever arrives. That is Cognito hiding who has an account. Send a new invitation instead. `users:evals-adjuster` and `users:cloud-test-users` make test users, the second only in `dev`: they send no email, and they keep the passwords in SSM as SecureStrings. Running either again gives its users new passwords. `mise run test:cloud` runs the backend's cloud tests only, so run the browser one yourself.

`users:personas` gives each Persona in [personas.json](frontend/web/src/shared/persona/personas.json) its own user, `persona-<id>`, with the Persona's name, role and Region. It sends no email, shows no password, and refuses any environment but `dev`. Each password is a SecureString in SSM, at `/aip-c01-capstone/dev/personas/<id>/password`: nobody needs to read or type one. **Run it again:**

- **when a password has leaked**: it gives all the Personas new ones, and the old ones stop working at once. It doesn't end a sign-in somebody already made with an old one: that lasts until its tokens expire;
- after a Persona was added or changed: it creates missing users and corrects changed ones. The deploy of `dev-tools` lets the token service hand out a new one. Also add a new one's username to `TEST_USERNAMES` (see below), which `mise run check-swept-personas` checks;
- when a Persona's user was changed or deleted by hand.

A Persona removed from the file keeps its Cognito user and its password in SSM. Delete both by hand.

The `cloud` tests that follow each deploy sign in as these test users, and fail until `users:evals-adjuster` and `users:cloud-test-users` have run once in the account. `users:cloud-test-users` needs the `dev-tools` stack, which has the `developer` group: without it, the command fails at its last user, `test-developer`. Run it again once the stack is applied.

Test Claims don't pile up: every day at 07:00 UTC the sweeper Lambda deletes the Claims that test users such as `evals-adjuster` and the Personas' opened more than 24 hours ago, with their rows and files. Test users are the ones named in `TEST_USERNAMES` in [sweep_test_claims.py](backend/claims-handling/core/src/claims_handling/application/sweep_test_claims.py); a new one has to be added there. It never touches anyone else's. A Claim that still awaits its Review has a state machine run waiting for it, which the sweeper stops first. An Eval Run starts the same Lambda with `{"owner": "evals-adjuster"}`, which removes that user's Claims whatever their age.

#### The dev-tools stack

[infra/stacks/dev-tools](infra/stacks/dev-tools/) holds everything that may exist only in `dev`. It refuses any other environment for good, which [ADR 0008](docs/adr/0008-dev-only-infrastructure-in-one-stack.md) explains. It has two things:

- **The `developer` group.** Who is in it may become any Persona. It is not a staff role: the APIs refuse a developer until they have become a Persona.
- **The Persona token service**, at `POST /dev-tools/persona-token` on the site's own address. It takes a Persona's id and answers with that Persona's ID token and when it expires. It serves only a developer who signed in on the site itself, so a Persona's token can't get the next one. The code is in [persona-tokens](backend/tooling/persona-tokens/).

**To get a developer login**, create one with your own email address. An email address also works for signing in, so it can belong to one user only: if your staff user already has yours, add `+dev` to it as here, which most mail providers still deliver to you. `--region` is required for every user, but means nothing for a developer:

```sh
mise run //infra:users:create --username ada-dev --email ada+dev@example.com --name "Ada Developer" --role developer --region TX
```

A user has one role. So running this for a user who is an Adjuster takes that role away: use a separate username. The change counts from their next sign-in.

The service needs the Personas' users, so run `mise run //infra:users:personas` once. If it answers `502`, a Persona's user or password is missing or wrong, and the same command repairs it. Every request leaves one line in the log group `/aws/lambda/<project>-dev-dev-tools-persona-tokens`, with who asked for which Persona and the outcome, and never a token or a password.

##### Switch Persona on the deployed site

Sign in on the `dev` site with your developer login, open the Dev Panel and choose a Persona, as on your machine. The difference is that here you become a real test user: the tab gets that user's own token, and the APIs and the live updates enforce its role and Region. **A Claim you open or review as a Persona is a real one in `dev`**, until the sweeper deletes it.

- The page says "Signing in as Adjuster (TX)…" while it waits for the token.
- **"Couldn't sign in as Adjuster (TX)"** names the reason and the command that repairs a broken test user. **Try again** asks once more, and **Back to myself** gives up. The app never carries on as you instead.
- The token is only in the tab's memory. The app asks for it again after a reload, and a few minutes before it expires, with your own sign-in each time. If the service can't answer then, the app asks every 30 seconds until the token has expired, and after that a few times within seconds. Only then do you see "Couldn't sign in". The tab stores only which Persona you chose.
- When your own sign-in runs out, you get the sign-in page. Sign in again and you are back to the Persona.
- **Sign out** ends your own sign-in, also while you are a Persona, and the tab forgets the Persona.
- If the Persona section shows an explanation instead of the list, you aren't signed in with a developer login. `prod` has no Persona section at all.

After a change to any of this, run the browser test by hand. It signs in on the site as `test-developer`, becomes "Adjuster (FL)", then "Analyst", and goes back. It opens no Claim:

```sh
mise run //frontend/web:test:cloud
```

It needs `users:cloud-test-users` and `users:personas` to have run once, and the `dev-tools` and `web` stacks and the app to be deployed. It runs the Analyst's sign-in test too.

##### Check the token service

After a change to the service, check by hand that it still refuses everyone else (CI doesn't run this one):

```sh
mise run //backend/tooling/persona-tokens:test:cloud
```

When `prod` is created, its deploy has to leave this stack out, and `web` needs a switch for it. Comments in [deploy.sh](infra/scripts/deploy.sh) and [web's dev_tools.tf](infra/stacks/web/dev_tools.tf) say how.

#### Deploy the document pipeline

The pipeline that reads an uploaded Proof of Loss is part of `claims-handling`, so the steps above deploy it: the intake bucket, the Bedrock Data Automation (BDA) project and blueprint, the state machine and one Lambda per step. Apply `web` after it, because the site's CSP has to allow the bucket the browser uploads to.

After a deploy, check what no local test can:

1. Run `mise run //backend/claims-handling/api:test:cloud`. It uploads a synthetic document and compares all 21 fields with what was printed on it. If `start-extraction` fails because the blueprint isn't usable, look at the blueprint's `LIVE` stage in the BDA console.
2. After a change to the blueprint or to `pol-001`, record the test responses again. Those in `backend/claims-handling/core/tests/bda_recorded/` come from real runs. Copy the `job_metadata.json`, the `custom_output` `result.json` and the `standard_output` `result.json` (as `standard_output.json`) of the new run from `extraction/<claim id>/<upload id>/` in the intake bucket. They stay there until the Claim is deleted. Then send exactly the page text to Comprehend:

   ```sh
   jq '{LanguageCode: "en", Text: .pages[0].representation.markdown}' standard_output.json > request.json
   aws comprehend detect-pii-entities --cli-input-json file://request.json > detect_pii_entities.json
   ```

   Delete `request.json`, put back the placeholders the folder's `README.txt` lists, so that no account id, bucket name or Claim id is committed, and run the unit and integration tests again.
3. When the first bill arrives, compare BDA's price per page with the expected $0.04. The project asks for standard output as well as the blueprint's, which may add $0.01.

Every document that was read gets a Redacted Copy: its text with the personal details masked, under `redacted/` in the intake bucket. What is masked: whatever Comprehend finds except dates, every policy number, and every personal value that was read as a field. That takes one Comprehend call per document, at $0.0001 per 100 characters. A one-page Proof of Loss costs about $0.003, and the longest text Comprehend takes (100 KB) about $0.10. If this step fails, the Claim still reaches Review with its fields, the page has a note, and there is no copy. No alarm goes off. The dashboard counts these as `RedactionsFailed`, and the step's log line `step failed` names the exception.

Open Claim pages hear of each step over a WebSocket at `/ws` on the site's own origin. A new environment needs `bootstrap` applied first, for the rights to deploy it. After `claims-handling` and `web`, publish the site: `config.json` then gets the `liveUrl` that the new app won't start without. Then look at the access log `/aws/apigateway/<project>-<env>-claims-handling-live` once: each connection shows an id, a route and the user's `sub`, and never a token.

A document that can't be read is no failed run. Its Claim reaches Awaiting Review with blank fields and the reason, and the Adjuster types in what the paper says. The run then waits, like any other, until the Review is submitted, however long that takes. A run that does fail is one that couldn't even store that: an alarm tells you, see the next section.

The account runs under a $30/month budget. It counts usage before credits and refunds, so it can fill up while AWS credits still pay the bill. When actual spend reaches 100 %, the cost-guard Lambda attaches a deny-all policy to every project role, and then pauses Macie, which no project role runs. The only way back is the manual `MISE_ENV=dev mise run //infra:cost-guard:reset`, which also turns Macie back on. If pausing Macie fails, the roles stay denied, the Lambda reports an error and AWS runs it again.

#### Macie

Amazon Macie looks for personal data in the intake bucket. `foundation` turns it on, `claims-handling` teaches it our policy-number format, and a task sets what OpenTofu can't: every day Macie reads a sample of the intake bucket and of no other. CI runs the task after each apply of `claims-handling`.

```sh
MISE_ENV=dev mise run //infra:macie:configure           # sets it; running it again changes nothing
MISE_ENV=dev mise run //infra:macie:configure --check   # only reports what differs, and exits 1 if anything does
MISE_ENV=dev mise run //infra:macie:verify-redacted     # reads every redacted copy now; exits 1 if it finds anything
```

- **First deploy:** apply `bootstrap` by hand first, for the new rights, then let CI deploy the rest. If Macie was ever turned on in the account by hand, creating it fails: run `MISE_ENV=dev mise x -- tofu import aws_macie2_account.this <account id>` in `infra/stacks/foundation` once.
- **What it costs:** applying `foundation` starts a free trial of 30 days. After it, Macie costs $0.10 per bucket in the Region a month, whether it reads the bucket or not, plus $1 per GB read, with the first GB each month free. For this account that is about $0.60 a month.
- **A new bucket** is read until the next run of `macie:configure`.
- **Buckets Macie can't see:** Macie refuses to leave out a bucket that isn't in its own list, so the task leaves it off and prints how many there are. That is no drift. One is there to stay: the state bucket, whose policy keeps out Macie too. Any other should be gone when you run the task again some minutes later, because Macie's list lags behind after Macie is turned on or a bucket is made. If the intake bucket itself is missing, the task says so and a deploy goes on, but `--check` exits 1 until Macie sees it. After the first deploy, run `--check` once more.
- **While Macie is paused**, a deploy leaves it paused and `macie:configure` changes nothing. After the reset, run the task again if anything was deployed meanwhile. A pause also cancels every Macie job that is running.

**`macie:verify-redacted` checks redaction on all copies at once.** Run it by hand after a full Eval Run has finished, which leaves about 35 copies. Finish before two things delete them: the daily sweep at 07:00 UTC, which takes Claims older than 24 hours, and the next Eval Run, which starts by deleting all of them. Run no `cloud` tests meanwhile, and above all not cost-guard's, which pauses Macie. The task fails rather than passes if copies vanished, if there were none, or if the job didn't finish. It needs your SSO session and costs less than a cent. Two limits: Macie recognises a Social Security number only near a word like "SSN", and a single file it couldn't read shows up only in the log group `/aws/macie/classificationjobs`.

To see that a finding reaches your inbox, plant one. The task then exits 1, naming the file, and the email arrives within a few minutes:

```sh
bucket=$(cd infra/stacks/claims-handling && MISE_ENV=dev mise x -- tofu output -raw intake_bucket_name)
echo "Policy number FL10000001" | aws s3 cp - "s3://$bucket/redacted/macie-test/finding.txt" --content-type text/plain
MISE_ENV=dev mise run //infra:macie:verify-redacted
aws s3 rm "s3://$bucket/redacted/macie-test/finding.txt"
```

#### Transaction Search

X-Ray writes every span it receives to the log group `aws/spans`, and indexes all of them, so that a trace is found by its `claim_id`. It is one setting for the whole account and lives in the `foundation` stack ([traces.tf](infra/stacks/foundation/traces.tf)). ADR 0002 says why.

**The first time, apply `foundation` twice.** AWS makes `aws/spans` itself, during the apply that turns Transaction Search on, and lets nobody else create that name. The next plan of `foundation` finds the group, imports it and sets its retention to 30 days. Until then it keeps spans for as long as AWS chose. The next deploy does it by itself, or do it right away:

```sh
export MISE_ENV=dev
mise run //infra:plan foundation && mise run //infra:apply foundation   # "1 to import"
aws logs describe-log-groups --log-group-name-prefix aws/spans --query 'logGroups[].retentionInDays'   # [30]
```

It can take 10 minutes after the first apply until new spans can be searched, so the `cloud` test that looks for a trace may fail once. Rerun it.

#### When an alarm arrives

CloudWatch emails the alert address when something needs a person, and the email says what to do first. The dashboard `<project>-<env>-claims-handling` in the CloudWatch console shows the rest. All of this needs your SSO session.

**Pipeline run failed.** Find the failed run in the Step Functions console and read which step failed and with which error. It is usually `ReceiveUpload` or `RecordFailure`: the steps in between catch their failures, a timeout included, so the Claim still reaches Review, if need be without fields. Only `States.Runtime` and `States.DataLimitExceeded` can fail the run in any other Lambda step, because their `States.ALL` [doesn't match those two](https://docs.aws.amazon.com/step-functions/latest/dg/concepts-error-handling.html). If the step's Lambda failed, its log line `step failed` names the exception; those two errors come from Step Functions itself, so only the console shows them. Fix the cause, then redrive the run:

```sh
aws stepfunctions redrive-execution --execution-arn "<the run's ARN>"
```

It carries on from the step that failed, with the same input. Finished steps don't run again, so a document isn't paid for twice. Four things to know:

- You have 14 days.
- It keeps the state machine it started with. A fix in a Lambda takes effect; a fix in the `.asl.json` doesn't.
- A run that ended in Awaiting Review after a failed extraction isn't a failed run, so there is nothing to redrive: the Adjuster finishes the Claim by hand. The dashboard counts these as `ExtractionsFailed`. A run from before the Review existed that ended in `ExtractionTimedOut` or `ExtractionUnavailable` can't be saved either: those were `Fail` states, not steps.
- Don't start a second run for the same upload instead. The guard takes it for a repeated event and ends it as `Stale`.

**Upload event undelivered.** S3 told EventBridge about an upload, but no run could be started, and the event went to the queue `<project>-<env>-claims-handling-undelivered-uploads`. No run knows of it, so there is nothing to redrive. The message's attributes `ERROR_CODE` and `ERROR_MESSAGE` say why. Fix that, then start the run by hand with the object's key, version id and etag from the message, and delete the message:

```sh
aws stepfunctions start-execution --state-machine-arn "<the proof-of-loss state machine>" \
  --input '{"key": "<key>", "version_id": "<version id>", "etag": "<etag>"}'
```

**Review signal failed.** A Review was submitted and stands, and the Adjuster sees a Reviewed Claim. Only the pipeline run that waited for it was never told, and would wait for up to a year. The same line also comes when an Adjuster replaced a document and the run of the old one couldn't be told; if it is still waiting, the next replacement tells it again. Find the API's log line `review signal failed`, which names the Claim, then find its run: search X-Ray for `annotation[claim_id] = "<id>"`, or look for the oldest running executions. Stop it:

```sh
aws stepfunctions stop-execution --execution-arn "<the run's ARN>" --cause "review signal failed"
```

A stopped run counts as aborted, not as failed, so no other alarm goes off. If many signals fail at once, look at the API function's right to `states:SendTaskSuccess` first.

**Unexpected API error.** It's a bug. Search the log group `/aws/lambda/<project>-<env>-claims-handling-api` in Logs Insights with `filter error_category = "about:blank"`. The line has the exception, the stack and the `trace_id`.

**API failing.** Look at the Aurora cluster first (is it available, does it wake up?), then at the API function's log.

**Live update undelivered.** The notifier couldn't tell an Adjuster's open pages that a Claim changed, and the event went to the queue `<project>-<env>-claims-handling-undelivered-live-updates`. Nothing is lost: a page asks the API again when it reconnects and when somebody comes back to its tab. Search the log group `/aws/lambda/<project>-<env>-claims-handling-live-notifier` for `notifier failed`, whose `error_leaf` names the cause. Fix that and purge the queue. Don't send the events again; they are old news.

**Personal data may still be in a redacted copy.** Macie sent this one, not CloudWatch. The email has the kind of data, the severity and the file, whose name holds the Claim's and the upload's id. Findings on the originals and on the extraction output are expected and send nothing. Open the finding in the Macie console, which shows where in the file it is. If it's a real miss, delete every version of the copy, because nobody should read it any more, and fix the redaction step. If Macie is wrong, archive the finding.

**The intake bucket may have become less private.** Macie saw a setting change: public access, sharing with another account, or encryption. The finding in the Macie console names the setting and who changed it. Run `MISE_ENV=dev mise run //infra:plan claims-handling`: the plan shows the change, and applying it puts the setting back.

**To follow one Claim**, open X-Ray traces in the CloudWatch console and search for `annotation[claim_id] = "<id>"`, or the same with `upload_id`. You get one trace per API request and one per pipeline run. The search works because X-Ray indexes every span (see [Transaction Search](#transaction-search)). A `trace_id` from a log line opens its trace directly.

**From a line in the access log** `/aws/apigateway/<project>-<env>-claims-handling-api` to its trace: that log has no `trace_id`, because API Gateway itself isn't traced. Search the log group `/aws/lambda/<project>-<env>-claims-handling-api` for the line's `request_id`, with `filter request_id = "<id>"`. That line of ours has the `trace_id`. If there is none, because the function crashed or ran out of time, take the line's `function_request_id` and search for `filter record.requestId = "<id>"`: Lambda's own lines name the trace too, after `Root=`. A `function_request_id` of `-` means that the request never reached the function, and `gateway_error` says why.

### The NFIP data

The historical NFIP records come from one FEMA file, pinned by checksum. [DATA_SOURCES.md](DATA_SOURCES.md) has the citation, the terms and every copy. The file itself is not in the repo: you work from a git-ignored copy in `.data/`. CI never downloads or loads it: loading is a person's job, from a level 3 setup.

First load, or after a change to the stack:

```sh
export AWS_PROFILE=<your dev account profile>   # nfip:* and the cloud test don't read infra/.env.dev.local
aws sso login
mise run nfip:fetch                                    # the pinned file, into .data/
MISE_ENV=dev mise run //infra:plan portfolio-analytics   # then read the plan
MISE_ENV=dev mise run //infra:apply portfolio-analytics
mise run nfip:load                                     # archive, rebuild the table, check its totals
mise run //backend/portfolio-analytics/admin:test:cloud
```

`nfip:load` can be run again at any time. It drops and rebuilds the table, so queries fail for the minute it takes. If it reports that totals differ, don't use the table until a load passes.

`nfip:fetch` tries FEMA first, which needs no AWS access. FEMA replaces its file about once a month, at the same URL, and keeps no old ones. If it no longer serves the pinned refresh, or can't be reached, `nfip:fetch` restores the snapshot that `nfip:load` archived in the lake bucket, and that needs the AWS sign-in above. Either way the file must match the pinned SHA-256. So load a refresh at least once before FEMA moves on: until then, the copies in `.data/` are the only ones.

To move to FEMA's current refresh, load the old one first, then:

```sh
mise run nfip:bump      # downloads it, recomputes the pin, replaces the file in .data/
mise run nfip:sample    # rewrites the test sample from that file
```

Then update [DATA_SOURCES.md](DATA_SOURCES.md), commit it all in one PR, and run `nfip:load`.

## The Golden Set

[backend/tooling/evals/golden/proof-of-loss/](backend/tooling/evals/golden/proof-of-loss/) holds 36 synthetic Proofs of Loss, each with a Source Record of its true values. `manifest.json` lists them, with a smoke subset of nine. claimgen makes them, by hand and never in `check`:

```sh
mise run //backend/tooling/claimgen:generate   # records, documents and manifest, from anchors.json
mise run //backend/tooling/claimgen:sample     # new anchors, from the pinned NFIP file in .data/ (nfip:fetch)
```

Run `generate` after changing a template, a defect or a field, look at the pages, and commit the result. The same anchors and seed always give the same Source Records, which a test checks. The PDFs may differ by a few bytes between machines.

### Eval Runs

There are two suites, each with a Baseline of its own: the Proof of Loss suite, described first, and the [Policy search suite](#the-policy-search-suite).

A run of the Proof of Loss suite uploads the golden documents to the deployed dev stack as `evals-adjuster`, waits until each is read, submits a Review that corrects every field to the truth, and records the answers. Then it scores the recordings offline: accuracy by field and by layout and noise, whether each defect was noticed, and whether a redacted copy still shows a personal detail.

```sh
mise run //backend/tooling/evals:run smoke                    # 9 documents, about $0.48
mise run //backend/tooling/evals:run full                     # all 36, about $1.91; compared with the Baseline
mise run //backend/tooling/evals:run full --update-baseline   # a full run that becomes the Baseline
mise run //backend/tooling/evals:score runs/<run id>          # score a recorded run again: offline, free
```

- **What it needs:** the applied stacks, the user from `//infra:users:evals-adjuster`, the documents (`git lfs pull --include="backend/tooling/evals/golden/**"`), and SSO credentials with `AWS_PROFILE` set. The cost is printed before anything is touched. No run takes more than 40 documents.
- **What it scores:** whatever is deployed, not your checkout. Only the Golden Set, the scorer and the Baseline come from the checkout.
- **What it leaves:** `backend/tooling/evals/runs/<run id>/`, which git ignores, with a file per document, `score.json` and `summary.md`. The exit code is 1 if the gate failed, and 2 if there was nothing to judge.
- **Start nothing else beside it:** a run first deletes every Claim of `evals-adjuster`. The `cloud` tests sign in as the same user, so a run started on a laptop while they go on breaks them, and their Claims can spoil the run. In CI the two wait for each other. `//infra:macie:verify-redacted` reads the copies a full run leaves: run it after one run has finished and before you start the next (see [Macie](#macie)).

Every run fails if a document doesn't finish within 10 minutes, or the run within 45 (what is left then counts as timed out, and the run still gets its score), a labelled value is still in a redacted copy, a defect is handled wrongly, or a Review gets another answer than it should. A full run also fails if it falls too far below the **Baseline**, `golden/proof-of-loss/baseline.json`: the gated accuracy by more than 2 points, any field by more than 2 documents, or with more false warnings. Handwriting under heavy noise is reported, but not part of the gated accuracy. The rules are in [gate.py](backend/tooling/evals/src/evals/gate.py).

**While there is no Baseline**, `run full` refuses to start, because it could only fail. A smoke run works: it says that it was compared with nothing. The same holds after the Golden Set changed, because the Baseline names the manifest it was scored on. Start a full run with `--update-baseline`; if none of the first four rules fails, it writes the file. Commit it in a PR of its own, with the run's summary in the description, so that somebody looks at the numbers that later runs are held to.

### The Policy search suite

It asks the 25 questions in [golden/settlement/policy-questions.json](backend/tooling/evals/golden/settlement/policy-questions.json) and checks that every clause an answer needs is among the first five passages. It always asks all of them. The questions have their own manifest, so changing one leaves the Proof of Loss Baseline valid.

```sh
mise run //backend/tooling/evals:run policy-search                     # about $0.23; compared with the Baseline
mise run //backend/tooling/evals:run policy-search --update-baseline   # a run that becomes the Baseline
mise run //backend/tooling/evals:score runs/<run id>                   # score it again; fetches a judge's late result
```

- **What it scores:** the search code of your checkout, on the index that is deployed. It starts the pipeline's own command, `python -m claims_handling_pipeline.search_policy_command` (JSON in, JSON out), as a separate process under the deployed search function's role. New passages count only after a deploy has indexed them.
- **What it needs:** the applied `bootstrap` and `claims-handling` stacks, and SSO credentials with `AWS_PROFILE` set. It signs in as nobody and opens no Claim, so it can run beside anything else. After the first deploy, `mise run //backend/tooling/evals:test:cloud` checks with one search that the role and the settings fit.
- **When it fails:** if more than one question fewer than in the Baseline got all its clauses, or if a search failed. The rules are in [gate.py](backend/tooling/evals/src/evals/policy_search/gate.py).
- **The judge** is a Bedrock evaluation job with Nova Pro. It gives two averages, ContextRelevance and ContextCoverage, which are reported and never fail a run. The verdict is there first; then the run waits up to 30 minutes for the job. Ctrl-C stops the job. If the job takes longer, `:score` fetches the result later.

**While there is no Baseline**, `run policy-search` refuses to start, and scoring a recorded run fails, both saying so. `--update-baseline` writes `golden/settlement/policy-search-baseline.json` if the run passes. It compares the run with the old Baseline first, unless there is none or the questions have changed.

## Pipelines

Six workflows, all in [.github/workflows/](.github/workflows/). Every tool comes from mise in CI as well, so if a job fails, the same `mise run` command reproduces the failure locally. No workflow holds AWS keys. Only jobs in a `dev-*` GitHub environment can assume an AWS role, through OIDC.

### [ci.yml](.github/workflows/ci.yml): the PR gate

Triggers: every pull request that's ready for review, and every push to `main`. Draft PRs run nothing; marking a PR ready runs everything. **Blocks merge:** every job below is a required check.

| Job (required check) | What it does | Run it locally |
| --- | --- | --- |
| `prek + check` | Every prek hook over every file, then `check`: only affected packages on a PR, the whole repo on `main` | `mise x -- prek run --all-files` and `mise run --affected //...:check` |
| `integration tests (Floci)` | The `integration` tier (affected packages on a PR) | `mise run --affected //...:test:integration` |
| `Betterleaks (full history)` | Secret scan over every commit, not just the working tree | `mise run scan-secrets:history` |
| `uv audit + bun audit` | Any known advisory in a lockfile fails | `mise run audit` |
| `zizmor (online) + actions lockfile` | Workflow security audit with online checks; every action pinned in `actions.lock` | `mise run zizmor:online` (needs `GH_TOKEN`) |
| `contract compat-check` | PRs only: breaking changes to the event schemas and the API's OpenAPI document, compared with the merge base. Reviewed additions to published lists are in [oasdiff-ignore.txt](backend/shared/contracts/oasdiff-ignore.txt) | `mise run compat-check` |

### [plan.yml](.github/workflows/plan.yml): the infra plan on PRs

Triggers: every ready pull request. A `changes` job first asks whether the PR touches anything a deploy builds or runs: a stack, a Lambda's code, the site, or the tools that build them (the list is in [deploy_paths.py](backend/tooling/repo-checks/src/repo_checks/deploy_paths.py)). If it doesn't, `plan` is skipped, and a skipped required check counts as passed. If `changes` itself fails, `plan` runs anyway, so a broken check can never skip the plan by accident. **Blocks merge:** yes, `bootstrap plan + IAM policy gate` is a required check. It covers every stack; the name is older than the others, and the ruleset on GitHub requires it by that name.

The job runs in the `dev-plan` environment with the read-only plan role: `mise run //infra:plan-all`. Stack by stack, it runs `tofu plan` and then the IAM Access Analyzer gate, whose `ERROR` and `SECURITY_WARNING` findings fail the PR. A stack that reads something no stack has published yet can't be planned, so it's left out with a notice in the job summary. The deploy from `main` publishes the value first, then plans and gates that stack. The log is public, so the job summary shows only each plan's add/change/destroy counts, and the account ID and alert email come from masked environment secrets. PRs from forks and from Dependabot don't get those secrets, so they skip this job. The same gate runs again in `apply` before anything reaches AWS.

### [apply.yml](.github/workflows/apply.yml): deploy from `main`

Triggers: every push to `main`, which in practice means every merged PR. It asks the same `changes` question as `plan`. If the answer is yes, `deploy every stack and the site` assumes the apply role in the `dev-apply` environment. That environment accepts deployments from `main` only, and a repo-check stops any other workflow from using it. **Blocks merge:** no, it runs after the merge. A failed deploy shows up as a red run on `main`.

The job runs `mise run //infra:deploy`:

1. Build the site, so a build that fails changes nothing in AWS.
2. For `bootstrap`, `foundation`, `claims-handling`, `portfolio-analytics`, `dev-tools` and `web`, in that order: plan, run the IAM gate on that exact plan, apply the saved plan. The next stack is planned only then, because it reads what this one published. Database migrations run inside the `claims-handling` apply, before the code that needs them. After that apply, `//infra:macie:configure` sets which bucket Macie reads.
3. Publish the site.

The first failure stops everything after it. So a failed migration leaves the old API code and the old site running. Deploys queue one after another and are never cancelled halfway.

Then `cloud tests against dev` runs in the `dev-test` environment, signed in as the test users: sign-in, Claims by form and one by upload, who may see which Claims, a search for a request's trace, and a check that the site serves the commit that was merged. The job fetches the one golden document it uploads from Git LFS. CI never runs the other `cloud` tests: the browser's and the Persona token service's are run by hand, the cost-guard's denies every project role and pauses Macie for a while, and the portfolio's needs the NFIP data, which CI doesn't load. The job waits while an Eval Run in CI goes on, which can take an hour, because both sign in as `evals-adjuster`.

#### When a deploy fails

Fix the cause, then use **Re-run failed jobs** on the run. Stacks that were already applied show no changes the second time.

- **"The role lacks a right."** The CI roles are defined in `bootstrap`, and a role can't use a right it doesn't have yet. Apply `bootstrap` by hand with SSO, then rerun: `MISE_ENV=dev mise run //infra:plan`, `//infra:validate-iam`, `//infra:apply`. A PR that needs new rights for its own plan has the same problem: apply `bootstrap` from its branch first.
- **"…reads the parameters above, but no stack before it published them."** The producing stack doesn't write that key. Add it to its `contract.tf`.
- **Applying `claims-handling` failed on the migration.** The error is in the migrator Lambda's log. Nothing newer than the schema is running, so fix the migration in a new PR.
- **Applying `claims-handling` failed on `index_policy`.** The ingestion Lambda's log names each passage that isn't indexed. If it says a service was unavailable, rerun the job.
- **The `cloud` tests failed.** The new version is already live. Fix forward, or revert the PR.

### [eval.yml](.github/workflows/eval.yml): Eval Runs

Triggers: by hand (Actions > eval > Run workflow, with `smoke`, `full` or `policy-search`), and the label `run-evals` on a pull request, which starts a smoke run. Never a push or a schedule, because each run costs money. **Blocks merge:** no.

**A labelled PR scores what is deployed from `main`, not the PR's own pipeline code.** The PR's part is the scorer, the Golden Set and the Baseline. So a change to the pipeline is scored after its merge: wait for `apply` to finish, its `cloud` tests included, then start a run by hand. To run again on the same PR, take the label off and put it back on.

`policy-search` is a job of its own, by hand only. Unlike the others it scores the search code of the branch you start it on. Its queue is the concurrency group `evals-policy-search`, so it waits only for other runs of the same suite. For its new Baseline, tick `update_baseline` and commit `policy-search-baseline.json` from the artifact.

Of the Proof of Loss suite, one run goes on at a time, and never beside `apply`'s `cloud` tests: they share the concurrency group `evals-adjuster`. Whatever comes later waits, in the order it came. GitHub's default would keep only the newest waiting job and cancel the one before it, so both jobs set `queue: max`, which lets up to 100 wait. Nothing that runs is cancelled. It runs in the `dev-test` environment with the test-runner role. The job summary shows the score, and the recordings are kept as an artifact for 30 days: download it, unpack it and use `:score` to score it again. For a new Baseline, tick `update_baseline` with `full`, and commit the `baseline.json` from the artifact. Drafts and PRs from forks or Dependabot run nothing.

### [weekly-scan.yml](.github/workflows/weekly-scan.yml): the weekly backstop

Triggers: Mondays at 06:17 UTC, or by hand from the Actions tab. It runs `osv-scanner` and the audits over the lockfiles. A new advisory can appear against a lockfile nobody has touched, and PR CI would never see it. Run it locally with `mise run osv-scan` and `mise run audit`. **Blocks merge:** no. A finding fails the run, and the fix lands in a normal PR.

### [release.yml](.github/workflows/release.yml): tag a release

Triggers: a push to `main` that changes `VERSION`, which in practice means a merged release PR (see [Releases](#releases)). It checks that every package manifest matches `VERSION`, creates the tag `v<version>` on that commit, and publishes a GitHub Release whose body is the version's `CHANGELOG.md` section. It holds only `contents: write`: no AWS, and nothing deploys from the tag; `apply` keeps deploying `main`. **Blocks merge:** no, it runs after the merge.

### The life of a change

1. **Branch** from `main`.
2. **Commit.** prek runs the fast subset of the gates on your staged files. Before you push, run `mise run --affected //...:check` for the full offline picture.
3. **Open a PR.** Open it as a draft while it's in progress; drafts run nothing. Mark it ready, and `ci` plus `plan` run.
4. **Merge.** The ruleset in [.github/rulesets/main.json](.github/rulesets/main.json) requires every `ci` job in the table above, plus `bootstrap plan + IAM policy gate`, to pass. Force-pushes to `main` and deleting `main` are blocked.
5. **On `main`.** `ci` runs again over the whole repo. If your change touched anything that's deployed, `apply` deploys every stack and the site, then runs the `cloud` tests against them.

### Releases

The repo has one version, in the root `VERSION` file, and every `pyproject.toml` and `package.json` copies it: the deployables ship together, so per-package versions would only add bookkeeping. The `check-versions` gate (in `check` and prek) fails if any manifest differs. A new package starts at the current version, not `0.0.0`.

To cut a release, on an up-to-date `main` with a clean tree:

```sh
mise run release          # the next version, worked out from the commits since the last v* tag
mise run release minor    # or force the bump: major, minor or patch
```

[git-cliff](https://git-cliff.org/) reads the [conventional commit](https://www.conventionalcommits.org/) titles since the last `v*` tag (so PR titles matter: `feat:` bumps the minor, `fix:` the patch; before 1.0 a breaking change bumps the minor too). The task writes `VERSION`, sets it in every manifest, `uv.lock` and `bun.lock`, regenerates `CHANGELOG.md` from [cliff.toml](cliff.toml), and opens a PR from `release/v<version>`. That PR goes through CI like any other; merging it runs `release.yml`. At runtime the version is a `Version` tag on every AWS resource, the SPA's `appMetadata`, and `capstone_platform.service_version()`, which is also the `service.version` of every span.

**Dependabot** ([.github/dependabot.yml](.github/dependabot.yml)) opens weekly PRs for uv, bun, GitHub Actions, the Docker Compose images and OpenTofu providers. Version updates wait 7 days after each release (security updates don't wait), matching the 7-day minimum release age that uv and bun enforce, so a bump it proposes is one the lockfiles will accept. Its PRs go through the same `ci` checks. `plan` is skipped for them, so for an infra bump the IAM gate first runs in `apply`, after the merge.

### One-time wiring

These things can't be seen in the workflow YAML, but the workflows depend on them. `mise run //infra:bootstrap:dev` sets up all of them. To rebuild the setup in a fresh account, run it again.

- **The [bootstrap stack](infra/stacks/bootstrap/)**: the S3 state bucket, the three OIDC CI roles (plan, apply, test runner) that each trust exactly one GitHub environment, the $30 budget, the cost-guard kill switch, and the topic that emails alarms.
- **GitHub environments**: `dev-plan`, `dev-apply` (deployments from `main` only) and `dev-test`. Each holds its role ARN in the variable `AWS_ROLE_ARN`. `dev-plan` and `dev-apply` also hold the plan inputs: the secrets `AWS_ACCOUNT_ID` and `BUDGET_ALERT_EMAIL`, and the variables `SSO_PERMISSION_SET_NAME` and `ANOMALY_MONITOR_ARN`. `dev-test` accepts any branch; the `apply` workflow uses it after a deploy, and `eval` for its runs, also from a pull request.
- **The label `run-evals`**, which starts `eval` on a pull request. The bootstrap doesn't make it: `gh label create run-evals --description "Score the deployed pipeline (smoke, costs money)"`.
- **The `main` ruleset**, uploaded from [.github/rulesets/main.json](.github/rulesets/main.json).
- **The release-tag ruleset**, uploaded from [.github/rulesets/tags.json](.github/rulesets/tags.json): anyone with write access can create a `v*` tag, but nobody can move or delete one.

## Keeping this file true

The `check-onboarding-docs` gate (`mise run check-onboarding-docs`, which also runs in `check` and prek) fails when:

- a workflow isn't mentioned here,
- a `mise run` command in this file or the README names a task that doesn't exist,
- a relative link is broken, or
- the README's file tree goes stale.

It can't check the prose. When you change how something works, update the paragraph that explains it in the same PR.
