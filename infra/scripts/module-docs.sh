#!/usr/bin/env bash
# Generate (or, with --check, verify) every module's README inputs/outputs
# section with terraform-docs (.terraform-docs.yml). Stacks have no README:
# terraform-docs is for reusable modules only (#42).
set -euo pipefail
infra="$(cd "$(dirname "$0")/.." && pwd)"

check=()
if [ "${1:-}" = "--check" ]; then check=(--output-check); fi

status=0
for root in $("$infra/scripts/roots.sh" modules); do
  terraform-docs --config "$infra/.terraform-docs.yml" ${check[@]+"${check[@]}"} "$infra/$root" >/dev/null ||
    { echo "$root/README.md is stale: run mise run //infra:docs" >&2; status=1; }
done
exit "$status"
