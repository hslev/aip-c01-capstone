#!/usr/bin/env bash
# Print every OpenTofu root under infra/ (stacks/* and modules/* that hold .tf
# files), one per line, relative to infra/. Pass `stacks` or `modules` to limit.
set -euo pipefail
cd "$(dirname "$0")/.."

# shellcheck disable=SC2048 # word-splitting the default is intended
for kind in ${*:-stacks modules}; do
  for dir in "$kind"/*/; do
    dir="${dir%/}"
    if compgen -G "$dir/*.tf" >/dev/null; then echo "$dir"; fi
  done
done
