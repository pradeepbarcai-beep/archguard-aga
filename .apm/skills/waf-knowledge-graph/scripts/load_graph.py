#!/usr/bin/env python3
"""Load the extracted knowledge graph JSON files into Neo4j.

Wrapper around ``archguard.ingestion.neo4j_loader`` from the waf-assess skill; all
arguments are passed through (see ``--help``). Relative paths are resolved
against the current working directory. Example:

    python .apm/skills/waf-knowledge-graph/scripts/load_graph.py --dry-run
"""

import sys
from pathlib import Path

# The archguard engine is shipped with the sibling waf-assess skill.
_ENGINE_DIR = Path(__file__).resolve().parents[2] / "waf-assess" / "scripts"
if str(_ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(_ENGINE_DIR))

from archguard.ingestion.neo4j_loader import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
