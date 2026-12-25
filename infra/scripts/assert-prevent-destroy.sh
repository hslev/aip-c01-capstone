#!/usr/bin/env bash
# Assert that each given resource address has prevent_destroy.
#
# Usage (from a stack dir): assert-prevent-destroy.sh <address>...
#
# tofu test can't read lifecycle settings, and expect_failures doesn't cover
# prevent_destroy errors. So tests/destroy_guard/ applies the stack with a
# mocked provider and lets the test's own cleanup try to destroy it: that
# cleanup must fail, naming every guarded address. Runs offline.
# Only listed addresses are checked; a fully destroyable stack fails them all.
set -euo pipefail

if [ "$#" -eq 0 ]; then
  echo "usage: $0 <resource address>..." >&2
  exit 2
fi

scratch="$(mktemp -d)"
trap 'rm -rf "$scratch"' EXIT
# Work on a copy: a failed cleanup writes errored_test.tfstate next to the config.
# Copy all of infra/ so relative module sources (../../modules/...) resolve.
infra="$(cd "$(dirname "$0")/.." && pwd)"
stack="$(pwd)"
cp -R "$infra" "$scratch/infra"
# Stacks also read files outside infra/ (migrations, the OpenAPI document).
for entry in "$infra"/../*; do
  [ "$(basename "$entry")" = infra ] || ln -s "$(cd "$(dirname "$entry")" && pwd)/$(basename "$entry")" "$scratch/"
done
cd "$scratch/infra/${stack#"$infra"/}"

# tofu test exits 0 even when its cleanup fails, so judge by the output.
# tofu test loads tests/terraform.tfvars only for tests/ itself.
shared=()
[[ -f tests/terraform.tfvars ]] && shared=(-var-file=tests/terraform.tfvars)
output="$(tofu test -no-color -test-directory=tests/destroy_guard ${shared[@]+"${shared[@]}"} 2>&1 || true)"

missing=0
for address in "$@"; do
  if grep -q "Resource instance ${address} has prevent_destroy set" <<<"$output"; then
    echo "prevent_destroy: ok   ${address}"
  else
    echo "prevent_destroy: FAIL ${address} can be destroyed (missing lifecycle { prevent_destroy = true })" >&2
    missing=1
  fi
done

if [ "$missing" -ne 0 ]; then
  echo "$output" >&2
fi
exit "$missing"
