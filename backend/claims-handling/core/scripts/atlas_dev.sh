#!/bin/sh
# Run Atlas with a throwaway Postgres: the image the integration tier pins, so
# there is one version to bump and it is Aurora's major.
set -eu
image="$(sed -n 's/^ *image: &pgvector //p' ../../../compose.floci.yaml)"
ATLAS_DEV_URL="docker+postgres://$image/dev?search_path=public"
export ATLAS_DEV_URL
exec atlas "$@" --env local
