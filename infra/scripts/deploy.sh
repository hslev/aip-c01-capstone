#!/usr/bin/env bash
# Take every stack through CI, in the order they read each other (#111). Real AWS.
#
#   plan    plan each stack and run the IAM policy gate on it (pull requests). A
#           stack whose inputs aren't published yet is reported and left out: only
#           a deploy can publish them.
#   deploy  the same, then apply that plan before the next stack is planned, and
#           publish the site last (`main`). After claims-handling, also set which
#           bucket Macie reads by itself (#120).
#
# The first failure stops everything after it. A failed database migration is one:
# it runs inside claims-handling's apply, before the code that needs it.
set -euo pipefail
cd "$(dirname "$0")/.."

mode=${1:-}
[[ "$mode" == plan || "$mode" == deploy ]] || { echo "usage: deploy.sh plan|deploy" >&2; exit 2; }
: "${TF_VAR_environment:?run with MISE_ENV=dev}"

# dev-tools exists only in dev and refuses any other environment, for good. When prod is
# created, leave it out of that deploy, and give web, which reads its contract, an "only
# in dev" switch (stacks/web/dev_tools.tf).
stacks=(bootstrap foundation claims-handling portfolio-analytics dev-tools web)
log=$(mktemp)
trap 'rm -f "$log"' EXIT

summary() { if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then printf '%s\n' "$@" >> "$GITHUB_STEP_SUMMARY"; fi; }

# fail WHAT: report the step that failed, and the way out if it was a missing right.
fail() {
  if grep -qE 'AccessDenied|not authorized to perform|UnauthorizedOperation' "$log"; then
    echo "deploy: the role lacks a right. CI can't grant what it doesn't have: apply bootstrap by hand with SSO, then rerun this job (DEVS.md, \"When a deploy fails\")." >&2
  fi
  summary "**$1 failed.** Nothing after it ran."
  echo "deploy: $1 failed; nothing after it ran" >&2
  exit 1
}

# step WHAT COMMAND...: run it, keeping its output for `fail`.
step() {
  local what=$1
  shift
  echo "== $what"
  "$@" 2>&1 | tee "$log" || fail "$what"
}

# A stack nobody added to the list above would never be deployed.
if [[ "$(printf 'stacks/%s\n' "${stacks[@]}" | sort)" != "$(scripts/roots.sh stacks | sort)" ]]; then
  echo "deploy: the stacks in scripts/deploy.sh aren't the folders in stacks/" >&2
  exit 1
fi

# Built before anything is applied, so a site that doesn't build changes nothing.
if [[ "$mode" == deploy ]]; then step "building the site" mise run //frontend/web:build; fi

for stack in "${stacks[@]}"; do
  step "looking up the inputs of $stack" scripts/missing-contracts.sh "$stack"
  missing=$(grep '^/' "$log" || true)
  if [[ -n "$missing" ]]; then
    if [[ "$mode" == deploy ]]; then
      echo "deploy: $stack reads the parameters above, but no stack before it published them" >&2
      fail "planning $stack"
    fi
    echo "::notice title=$stack not planned::It reads parameters that aren't deployed yet. The deploy from main publishes them and then plans $stack."
    summary "### $stack: not planned" "" "These inputs aren't deployed yet; the deploy from \`main\` publishes them first." '```' "$missing" '```'
    continue
  fi

  step "planning $stack" mise run //infra:plan "$stack"
  # Only the counts: job summaries are not masked like the log.
  summary "### $stack plan" "" "$(sed 's/\x1b\[[0-9;]*m//g' "$log" | grep -E '^(Plan:|No changes)' || true)"
  step "checking the IAM policies of $stack" mise run //infra:validate-iam "stacks/$stack/plan.json"
  [[ "$mode" == deploy ]] || continue
  step "applying $stack" mise run //infra:apply "$stack"
  # Macie reads every bucket it isn't told to leave out, and OpenTofu can't tell it.
  if [[ "$stack" == claims-handling ]]; then
    step "pointing Macie at the intake bucket" mise run //infra:macie:configure
  fi
done

[[ "$mode" == deploy ]] || exit 0

step "publishing the site" mise run //infra:web:publish
# Cognito sends users back only to an origin foundation knows, and foundation is
# applied first: a new site's address reaches it through a commit.
site=$(grep -oE 'https://[a-z0-9.-]+' "$log" | tail -n 1)
callbacks=$(tofu -chdir=stacks/foundation output -json web_callback_urls)
if ! jq -e --arg url "$site/" 'index($url) != null' <<<"$callbacks" >/dev/null; then
  tfvars="infra/stacks/foundation/envs/$TF_VAR_environment.tfvars"
  echo "::warning title=Nobody can sign in yet::Cognito doesn't know the site. Set web_origins = [\"$site\"] in $tfvars and merge that."
  summary "**Nobody can sign in yet.** Set \`web_origins = [\"$site\"]\` in \`$tfvars\` and merge that."
fi
