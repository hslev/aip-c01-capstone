#!/usr/bin/env bash
# tofu validate every stack and module, with the backend disabled (offline).
set -euo pipefail
infra="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p "$TF_PLUGIN_CACHE_DIR"

status=0
for root in $("$infra/scripts/roots.sh"); do
  echo "== tofu validate $root"
  # errexit is off inside `( ... ) || status=1`, so chain with &&.
  (
    cd "$infra/$root" &&
      tofu init -backend=false -lockfile=readonly -no-color >/dev/null &&
      tofu validate -no-color
  ) || status=1
done
exit "$status"
