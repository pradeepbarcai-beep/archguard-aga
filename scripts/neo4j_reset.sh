#!/usr/bin/env bash
# Remove the Neo4j container and its data/log volumes so the next start
# reseeds the database from docker/neo4j/backups/neo4j.dump.
set -euo pipefail

cd "$(dirname "$0")/.."

if [[ "${1:-}" != "--yes" ]]; then
    read -r -p "This deletes all data in the archguard_neo4j_data volume. Continue? [y/N] " answer
    [[ "${answer}" =~ ^[Yy]$ ]] || { echo "Aborted."; exit 1; }
fi

docker compose down --volumes
echo "Neo4j volumes removed. Run 'docker compose up -d --build --wait' to reseed."
