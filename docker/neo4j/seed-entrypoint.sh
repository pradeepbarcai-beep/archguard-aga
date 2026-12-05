#!/bin/bash
# Seed an empty data volume from the committed dump, then hand off to the
# official Neo4j entrypoint.
set -euo pipefail

database="${NEO4J_SEED_DATABASE:-neo4j}"
dump_file="/backups/${database}.dump"

if [[ "${1:-}" == "neo4j" && ! -d "/data/databases/${database}" && -f "${dump_file}" ]]; then
    echo "Seeding database '${database}' from ${dump_file}"
    neo4j-admin database load "${database}" --from-path=/backups --overwrite-destination=false
    chown -R neo4j:neo4j /data
fi

exec /startup/docker-entrypoint.sh "$@"
