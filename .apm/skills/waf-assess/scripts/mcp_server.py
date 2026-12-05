#!/usr/bin/env python3
"""Launcher for the ArchGuard MCP server (stdio JSON-RPC).

Equivalent to ``python -m archguard.mcp_server`` but works without the
archguard package on ``sys.path``:

    python .apm/skills/waf-assess/scripts/mcp_server.py
"""

import sys
from pathlib import Path

_ENGINE_DIR = Path(__file__).resolve().parent
if str(_ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(_ENGINE_DIR))

from archguard.mcp_server import main  # noqa: E402

if __name__ == "__main__":
    main()
