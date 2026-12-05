#!/usr/bin/env bash
# Export the Neo4j database to docker/neo4j/backups/<database>.dump so it can
# be committed. Community edition only supports offline dumps, so the
# container is stopped for the duration of the dump.
set -euo pipefail

cd "$(dirname "$0")/.."
database="${1:-neo4j}"

was_running="$(docker compose ps --status running --quiet neo4j)"
if [[ -n "${was_running}" ]]; then
    docker compose stop neo4j
fi

docker compose run --rm --no-deps --entrypoint neo4j-admin neo4j \
    database dump "${database}" --to-path=/backups --overwrite-destination=true

if [[ -n "${was_running}" ]]; then
    docker compose up -d --wait neo4j
fi

echo "Wrote docker/neo4j/backups/${database}.dump"
