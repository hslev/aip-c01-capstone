#!/usr/bin/env bash
# Run each stack's tofu tests (mock providers, offline). A stack with
# tests/destroy_guard/must_survive.txt also gets the prevent_destroy guard for
# every address listed there.
set -euo pipefail
infra="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p "$TF_PLUGIN_CACHE_DIR"

guard() {
  local guarded="tests/destroy_guard/must_survive.txt"
  [ -f "$guarded" ] || return 0
  # shellcheck disable=SC2046 # one address per line, no spaces
  "$infra/scripts/assert-prevent-destroy.sh" $(grep -v '^#' "$guarded")
}

status=0
for root in $("$infra/scripts/roots.sh" stacks modules); do
  [ -d "$infra/$root/tests" ] || continue
  echo "== tofu test $root"
  # errexit is off inside `( ... ) || status=1`, so chain with &&.
  (
    cd "$infra/$root" &&
      tofu init -backend=false -lockfile=readonly -no-color >/dev/null &&
      tofu test -no-color &&
      guard
  ) || status=1
done
exit "$status"
