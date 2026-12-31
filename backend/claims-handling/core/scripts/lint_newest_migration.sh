#!/bin/sh
# Fail when Atlas finds that the newest migration isn't expand-only: that it destroys
# something, or that existing rows can break it. Atlas doesn't find everything: a new
# CHECK or a changed column type passes. MIGRATIONS_DIR points the planted fixtures at
# a folder of their own, which no later migration can make stale.
set -eu
migrations="${MIGRATIONS_DIR:-src/claims_handling/adapters/postgres/migrations}"
exec sh scripts/atlas_dev.sh migrate lint --latest 1 --var "migrations=$migrations"
