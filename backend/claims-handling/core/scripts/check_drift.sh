#!/bin/sh
# Fail when schema.sql and the migrations disagree, or when the newest migration
# would destroy something: Atlas writes a migration for any difference, so there
# must be nothing left to write. It writes into a copy, never the real folder.
set -eu
migrations=src/claims_handling/adapters/postgres/migrations
copy="$(mktemp -d)"
trap 'rm -rf "$copy"' EXIT
cp "$migrations"/* "$copy"

sh scripts/atlas_dev.sh migrate diff drift --var "migrations=$copy"
if ! diff -r "$migrations" "$copy" >&2; then
  echo "migrations:drift: schema.sql has changes no migration makes; run" \
    "'mise run //backend/claims-handling/core:migration <name>'" >&2
  exit 1
fi
sh scripts/atlas_dev.sh migrate lint --latest 1
