#!/bin/sh
# Fail when Atlas finds that the newest migration isn't expand-only: that it destroys
# something, or that existing rows can break it. Atlas doesn't find everything: a new
# CHECK or a changed column type passes. MIGRATIONS_DIR points the planted fixtures at
# a folder of their own, which no later migration can make stale.
set -eu
migrations="${MIGRATIONS_DIR:-src/claims_handling/adapters/postgres/migrations}"
# A signed migration is never edited, so it can't carry Atlas's own `nolint`. Only the
# newest is linted: delete this once there is a newer one.
# MF103 -- its NOT NULL column shipped with the initial schema, before any rows (expires 2027-06-30)
accepted=20261224010943_one_claim_per_request.sql

allow=false
if [ "$(basename "$(printf '%s\n' "$migrations"/*.sql | tail -n 1)")" = "$accepted" ]; then
  allow=true
fi
exec sh scripts/atlas_dev.sh migrate lint --latest 1 \
  --var "migrations=$migrations" --var "allow_data_dependent=$allow"
