#!/bin/sh
# Fail when the newest migration isn't expand-only: when it destroys something, or
# makes a change that existing rows can break. MIGRATIONS_DIR points the planted
# fixtures at a folder of their own, which no later migration can make stale.
set -eu
migrations="${MIGRATIONS_DIR:-src/claims_handling/adapters/postgres/migrations}"
# It adds a NOT NULL column without a default, but shipped together with the initial
# schema, so no table had rows. A signed migration is never edited, so it can't carry
# Atlas's own `nolint`. Only the newest is linted: delete this once there is a newer one.
accepted=20261224010943_one_claim_per_request.sql

allow=false
if [ "$(basename "$(printf '%s\n' "$migrations"/*.sql | tail -n 1)")" = "$accepted" ]; then
  allow=true
fi
exec sh scripts/atlas_dev.sh migrate lint --latest 1 \
  --var "migrations=$migrations" --var "allow_data_dependent=$allow"
