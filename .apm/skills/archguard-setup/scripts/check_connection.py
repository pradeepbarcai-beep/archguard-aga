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

    graph_backend = (getattr(settings, "graph_backend", "auto") or "auto").lower()

    if graph_backend in ("auto", "neo4j"):
        from archguard.graph.client import close_driver, get_driver, is_neo4j_configured, verify_connection

        neo4j_ok = False
        if is_neo4j_configured():
            try:
                verify_connection()
                with get_driver().session(database=settings.neo4j_database) as session:
                    nodes = session.run("MATCH (n) RETURN count(n) AS nodes").single()["nodes"]
                print(f"Neo4j: OK ({settings.neo4j_uri}, database {settings.neo4j_database}, {nodes} nodes)")
                neo4j_ok = True
                if not nodes:
                    print("Neo4j is empty: load the knowledge graph (see the waf-knowledge-graph skill).")
                    if graph_backend == "neo4j":
                        return 1
            except Exception as error:  # noqa: BLE001 - report any connection problem to the user
                if graph_backend == "neo4j":
                    print(f"Neo4j: NOT reachable at {settings.neo4j_uri} ({error})")
                    return 1
                print(f"Neo4j: not reachable at {settings.neo4j_uri} ({error}). Checking embedded Kùzu fallback...")
            finally:
                close_driver()
        elif graph_backend == "neo4j":
            print("Neo4j: not configured (NEO4J_URI/USERNAME/PASSWORD unset).")
            return 1
        else:
            print("Neo4j: not configured. Checking embedded Kùzu fallback...")

        if neo4j_ok:
            return 0

    # Embedded Kùzu check / fallback
    try:
        from archguard.graph.kuzu_provider import count_kuzu_nodes, ensure_kuzu_database, is_kuzu_available

        if not is_kuzu_available():
            print("Graph backend: Kùzu package is not installed. Install with 'pip install kuzu'.")
            return 1

        ensure_kuzu_database()
        nodes = count_kuzu_nodes()
        print(f"Graph backend: Kùzu embedded (path: {settings.kuzu_db_path}, {nodes} nodes)")
        if not nodes:
            print("Kùzu database is empty: ensure 'data/processed' contains WAF graph JSON files.")
            return 1
        return 0
    except Exception as error:
        print(f"Graph backend error: {error}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
