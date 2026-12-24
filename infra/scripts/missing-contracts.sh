#!/usr/bin/env bash
# Print the SSM parameters a stack reads through its contract modules that nobody
# has published yet, one per line; nothing when the stack can be planned (#111).
# Real AWS. Fails if it can't tell, for example without the right to read them.
#
# Usage: scripts/missing-contracts.sh <stack>
set -euo pipefail
cd "$(dirname "$0")/.."

stack=${1:?usage: missing-contracts.sh <stack>}
: "${TF_VAR_environment:?run with MISE_ENV=dev}"

contracts=$(cat "stacks/$stack"/*.tf | grep -oE 'modules/[a-z0-9-]+-contract"' | tr -d '"' | sort -u || true)
for contract in $contracts; do
  producer=$(basename "$contract" -contract)
  names=()
  while IFS= read -r key; do
    names+=("/aip-c01-capstone/$TF_VAR_environment/$producer/$key")
  done < <(jq -r '.[]' "$contract/keys.json")
  answer=$(aws ssm get-parameters --region "${AWS_REGION:-us-east-1}" --output json --names "${names[@]}")
  jq -r '.InvalidParameters[]' <<<"$answer"
done
