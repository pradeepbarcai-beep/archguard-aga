#!/usr/bin/env python3
"""Verify and initialize the ArchGuard runtime environment.

Checks Gemini/Vertex AI access and initializes or verifies the graph database
backend (embedded Kùzu or Neo4j) based on the current configuration.

Run it from the project root with the ArchGuard environment's interpreter:

    .archguard/venv/bin/python <skills-dir>/archguard-setup/scripts/verify_setup.py

Secrets are never printed. Returns exit code 0 when the environment is ready.
"""

import shutil
import subprocess
import sys
from pathlib import Path

_ENGINE_DIR = Path(__file__).resolve().parents[2] / "waf-assess" / "scripts"
if str(_ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(_ENGINE_DIR))


def _try_start_neo4j_container(compose_file: Path) -> bool:
    """Attempt to start local Neo4j container using docker compose."""
    if not compose_file.is_file() or not shutil.which("docker"):
        return False
    try:
        print(f"[*] Neo4j not running. Found {compose_file.name}, attempting to start container...")
        result = subprocess.run(
            ["docker", "compose", "-f", str(compose_file), "up", "-d", "--wait"],
            capture_output=True,
            text=True,
            timeout=60,
        )
        return result.returncode == 0
    except Exception as err:
        print(f"[-] Could not auto-start Neo4j container: {err}")
        return False


def main() -> int:
    print("=" * 60)
    print("  ArchGuard Runtime & Database Verification")
    print("=" * 60)

    try:
        from archguard.config.settings import get_llm_settings, settings, workspace_dir
    except ValueError as error:
        print(f"[x] Configuration error: {error}")
        return 1

    # 1. Verify LLM / Gemini access
    llm_ok = False
    try:
        llm = get_llm_settings()
        backend_name = "Vertex AI" if llm.use_vertexai else "Gemini API key"
        print(f"[+] LLM: OK ({backend_name}, model: {llm.model})")
        llm_ok = True
    except ValueError as error:
        print(f"[!] LLM: Not configured ({error}).")
        print("    Assessments requiring Gemini will fail; offline profile (--profile waf-pillar-keyword-v1) will still work.")

    # 2. Verify or initialize Graph Database
    graph_backend = (getattr(settings, "graph_backend", "auto") or "auto").lower()
    graph_ok = False

    if graph_backend in ("auto", "neo4j"):
        from archguard.graph.client import close_driver, get_driver, is_neo4j_configured, verify_connection

        if is_neo4j_configured():
            try:
                verify_connection()
            except Exception:
                # Try auto-starting via docker compose if available in repo
                compose_file = workspace_dir() / getattr(settings, "compose_file", "docker-compose.yml")
                if _try_start_neo4j_container(compose_file):
                    try:
                        verify_connection()
                    except Exception:
                        pass

            try:
                verify_connection()
                with get_driver().session(database=settings.neo4j_database) as session:
                    nodes = session.run("MATCH (n) RETURN count(n) AS nodes").single()["nodes"]
                print(f"[+] Neo4j: OK ({settings.neo4j_uri}, database: {settings.neo4j_database}, {nodes} nodes)")
                if not nodes:
                    print("[!] Neo4j is empty: load the knowledge graph (see waf-knowledge-graph skill).")
                    if graph_backend == "neo4j":
                        return 1
                else:
                    graph_ok = True
            except Exception as error:
                if graph_backend == "neo4j":
                    print(f"[x] Neo4j: NOT reachable at {settings.neo4j_uri} ({error})")
                    return 1
                print(f"[-] Neo4j: Not reachable at {settings.neo4j_uri}. Falling back to embedded Kùzu...")
            finally:
                close_driver()
        elif graph_backend == "neo4j":
            print("[x] Neo4j: not configured (NEO4J_URI/USERNAME/PASSWORD unset).")
            return 1
        else:
            print("[i] Neo4j: Unconfigured. Initializing embedded Kùzu fallback...")

        if graph_ok:
            print("\n[+] ArchGuard runtime verification successful! The environment is ready.")
            return 0

    # Embedded Kùzu check / initialization
    try:
        from archguard.graph.kuzu_provider import count_kuzu_nodes, ensure_kuzu_database, is_kuzu_available

        if not is_kuzu_available():
            print("[x] Graph backend: 'kuzu' package is not installed. Install with 'pip install kuzu'.")
            return 1

        db_path = settings.kuzu_db_path
        initial_existed = db_path.exists() if hasattr(db_path, "exists") else False

        ensure_kuzu_database()
        nodes = count_kuzu_nodes()

        status_action = "verified" if initial_existed else "initialized & loaded"
        print(f"[+] Graph backend: Kùzu embedded ({status_action} at {db_path}, {nodes} nodes)")

        if not nodes:
            print("[!] Kùzu database is empty: ensure 'data/processed' contains WAF graph JSON files.")
            return 1

        graph_ok = True
    except Exception as error:
        print(f"[x] Graph backend error: {error}")
        return 1

    print("\n[+] ArchGuard runtime verification successful! The environment is ready.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
