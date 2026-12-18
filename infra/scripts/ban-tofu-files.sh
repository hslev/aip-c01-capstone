#!/usr/bin/env bash
# Rule no-tofu-files: OpenTofu code uses .tf only. tflint and trivy silently
# skip .tofu / .tofutest.hcl files, so one would hide code from every gate.
set -euo pipefail
cd "$(dirname "$0")/.."

found="$(find . -path '*/.terraform*' -prune -o \( -name '*.tofu' -o -name '*.tofutest.hcl' \) -print)"
if [ -n "$found" ]; then
  echo "no-tofu-files: rename to .tf / .tftest.hcl (tflint and trivy skip these):" >&2
  echo "$found" >&2
  exit 1
fi
