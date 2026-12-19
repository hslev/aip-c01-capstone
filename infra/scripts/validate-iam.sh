#!/usr/bin/env bash
# IAM Access Analyzer gate on a stack's plan JSON (#61). Real AWS: needs
# credentials that may call access-analyzer:ValidatePolicy and CheckNoNewAccess
# (the CI plan role, or the owner's SSO role).
#
#   1. Self-test: the planted overly broad policy (policies/planted/) must be
#      blocked, or the gate is dead and the run fails.
#   2. validate: ERROR and SECURITY_WARNING findings fail, except an accepted
#      finding listed in the root audit-ignores.toml (tool = "iam-validator",
#      exact plan addresses; reason and expiry enforced by the suppression guard).
#   3. check-no-new-access against policies/iam-reference.json: advisory,
#      printed but never failing.
#
# Usage: scripts/validate-iam.sh [plan.json] (default stacks/bootstrap/plan.json)
# Blind spot: policies whose JSON is unknown at plan time (a new policy that
# references a resource created in the same plan) are skipped by the tool.
set -euo pipefail
cd "$(dirname "$0")/.."

plan_json=${1:-stacks/bootstrap/plan.json}
region=${AWS_REGION:-us-east-1}
planted=policies/planted/overly-broad.plan.json
reference=policies/iam-reference.json
[[ -f "$plan_json" ]] || { echo "validate-iam: $plan_json missing; run mise run //infra:plan first" >&2; exit 1; }

validator() { uv run --frozen --all-packages tf-policy-validator "$@"; }
config=policies/iam-validator.yaml
summary() { if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then printf '%s\n' "$@" >> "$GITHUB_STEP_SUMMARY"; fi; }
# One line per finding, e.g. "SECURITY_WARNING PASS_ROLE_WITH_STAR_IN_RESOURCE
# (aws_iam_role_policy.x)"; FINDING_LINE is the jq format both lists use.
FINDING_LINE='"\(.findingType) \(.code) (\(.policyName))"'
# is_report OUT: the validator printed a findings report (it didn't crash).
is_report() { jq -e 'has("BlockingFindings")' <<<"$1" >/dev/null 2>&1; }
finding_lines() { jq -r "(.BlockingFindings // []) + (.NonBlockingFindings // []) | .[] | $FINDING_LINE" <<<"$1" 2>/dev/null || true; }
# validate_plan PLAN_JSON: ERROR and SECURITY_WARNING findings block.
validate_plan() {
  validator validate --config "$config" --template-path "$1" --region "$region" \
    --treat-finding-type-as-blocking ERROR,SECURITY_WARNING
}

echo "== self-test: the planted policy must be blocked"
rc=0
out=$(validate_plan "$planted") || rc=$?
# A crash (e.g. no usable credentials) prints no findings report: say so,
# rather than blame the gate.
if ! is_report "$out"; then
  printf '%s\n' "$out" >&2
  echo "validate-iam: the validator failed to run (exit $rc); see its error above (credentials?)" >&2
  exit 1
fi
if (( rc == 0 )) || [[ "$out" != *PASS_ROLE_WITH_STAR_IN_RESOURCE* ]]; then
  printf '%s\n' "$out" >&2
  echo "validate-iam: the planted iam:PassRole-on-* policy was not blocked; the gate is broken" >&2
  exit 1
fi
echo "ok: blocked (PASS_ROLE_WITH_STAR_IN_RESOURCE)"

echo "== validate $plan_json (ERROR, SECURITY_WARNING block)"
rc=0
out=$(validate_plan "$plan_json") || rc=$?
printf '%s\n' "$out"
summary "### IAM Access Analyzer: validate" ""
if ! is_report "$out"; then
  summary "**The validator failed to run** (exit $rc); see the job log."
  echo "validate-iam: the validator crashed or printed no findings report (exit $rc)" >&2
  exit 1
fi
# The tool's own --ignore-finding matches a bare resource name (`function`)
# that every module instance shares, so accepted findings are dropped here by
# exact (code, plan address) instead.
ignores=$(uv run --frozen --all-packages python -m repo_checks.audit_ignores iam-validator)
out=$(jq --argjson ign "$ignores" '
  def accepted: . as $f | any($ign[]; .code == $f.code and .policyName == $f.policyName);
  .AcceptedFindings = [.BlockingFindings[] | select(accepted)]
  | .BlockingFindings = [.BlockingFindings[] | select(accepted | not)]' <<<"$out")
accepted=$(jq -r ".AcceptedFindings[] | $FINDING_LINE" <<<"$out")
if [[ -n "$accepted" ]]; then
  echo "accepted (audit-ignores.toml):"
  printf '  %s\n' "${accepted//$'\n'/$'\n'  }"
fi
if [[ $(jq '.BlockingFindings | length' <<<"$out") != 0 ]]; then
  summary "**Blocked.** Findings:" "" '```' "$(finding_lines "$out")" '```'
  echo "validate-iam: blocking findings above" >&2
  exit 2
fi
findings=$(finding_lines "$out")
summary "Passed (no ERROR or SECURITY_WARNING)." "" "${findings:+Non-blocking: }" '```' "${findings:-none}" '```' \
  ${accepted:+"Accepted in audit-ignores.toml:" '```' "$accepted" '```'}

echo "== check-no-new-access vs $reference (advisory)"
rc=0
out=$(validator check-no-new-access --config "$config" --template-path "$plan_json" --region "$region" \
  --reference-policy "$reference" --reference-policy-type identity --treat-findings-as-non-blocking) || rc=$?
printf '%s\n' "$out"
# AWS refuses to analyse a Deny-only policy: it can grant nothing, so that
# refusal is no new access. Dropped for the cost-guard deny (#63) alone, so a
# new Deny-only policy still shows up here for a look.
if is_report "$out"; then
  out=$(jq '.BlockingFindings |= map(select(
    ((.code | endswith("CheckNoNewAccessInvalidParameterException"))
      and .message == $deny_only and .policyName == $deny_policy) | not))' \
    --arg deny_only "You must include at least one allow statement for analysis." \
    --arg deny_policy "aws_iam_policy.cost_guard_deny_all" <<<"$out")
fi
findings=$(finding_lines "$out")
summary "### IAM Access Analyzer: check-no-new-access (advisory)" "" '```' "${findings:-no new access beyond the reference}" '```'
# --treat-findings-as-non-blocking still files them as blocking and exits 2,
# so only output that isn't a findings report means the check failed to run.
if ! is_report "$out"; then
  echo "validate-iam: check-no-new-access could not run (exit $rc); advisory only" >&2
elif [[ -n "$findings" ]]; then
  echo "validate-iam: new access beyond the reference (advisory, not blocking):" >&2
  printf '  %s\n' "${findings//$'\n'/$'\n'  }" >&2
fi
exit 0
