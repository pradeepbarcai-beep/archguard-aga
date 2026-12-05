#!/usr/bin/env python3
"""Check that ArchGuard can reach Neo4j and that the Gemini settings are valid.

Run it from the project root with the ArchGuard environment's interpreter:

    .archguard/venv/bin/python <skills-dir>/archguard-setup/scripts/check_connection.py

Secrets are never printed. The exit code is 0 when Neo4j is reachable and
holds the knowledge graph, otherwise 1.
"""

import sys
from pathlib import Path

_ENGINE_DIR = Path(__file__).resolve().parents[2] / "waf-assess" / "scripts"
if str(_ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(_ENGINE_DIR))


def main() -> int:
    try:
        from archguard.config.settings import get_llm_settings, settings
    except ValueError as error:
        print(f"Configuration error: {error}")
        return 1

    try:
        llm = get_llm_settings()
        backend = "Vertex AI" if llm.use_vertexai else "Gemini API key"
        print(f"Gemini: OK ({backend}, model {llm.model})")
    except ValueError as error:
        print(f"Gemini: not configured ({error}). Only the offline profile waf-pillar-keyword-v1 will work.")

    from archguard.graph.client import close_driver, get_driver, verify_connection

    try:
        verify_connection()
        with get_driver().session(database=settings.neo4j_database) as session:
            nodes = session.run("MATCH (n) RETURN count(n) AS nodes").single()["nodes"]
    except Exception as error:  # noqa: BLE001 - report any connection problem to the user
        print(f"Neo4j: NOT reachable at {settings.neo4j_uri} ({error})")
        return 1
    finally:
        close_driver()
    print(f"Neo4j: OK ({settings.neo4j_uri}, database {settings.neo4j_database}, {nodes} nodes)")
    if not nodes:
        print("Neo4j is empty: load the knowledge graph (see the waf-knowledge-graph skill).")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
