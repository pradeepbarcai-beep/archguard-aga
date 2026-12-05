#!/usr/bin/env python3
"""ArchGuard Model Context Protocol (MCP) Server.

Exposes ArchGuard's Well-Architected Framework assessment tools to any
MCP-compliant client (Claude Code, GitHub Copilot, Cursor, Codex, OpenCode,
Windsurf, Devin).

This server communicates via JSON-RPC 2.0 over standard I/O (stdio). Run it
with ``python -m archguard.mcp_server`` (the APM manifest does this through
the ``.archguard/venv`` created by the archguard-setup skill) or with the
``scripts/mcp_server.py`` launcher of the waf-assess skill.
"""

import inspect
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

# Ensure the folder that contains the archguard package is on sys.path
_ENGINE_DIR = Path(__file__).resolve().parents[1]
if str(_ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(_ENGINE_DIR))

# Setup logging to stderr (stdout is reserved for JSON-RPC messages)
logging.basicConfig(
    stream=sys.stderr,
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("archguard-aga-mcp")

# The server never starts Docker itself. The Neo4j and Gemini settings come
# from the MCP configuration or the workspace .env file; they are read on the
# first tool call (assessment_tools is imported lazily), so initialize and
# tools/list work before anything is configured, and a missing setting is
# reported as a tool error.
os.environ.setdefault("ARCHGUARD_SKIP_DOCKER_CHECK", "1")

_assessment_tools = None

def get_tools_module():
    global _assessment_tools
    if _assessment_tools is None:
        try:
            from archguard.tools import assessment_tools
            _assessment_tools = assessment_tools
        except Exception as e:
            logger.error("Failed to load assessment_tools: %s", e)
            raise
    return _assessment_tools

# Tool registry with schema definitions
_TOOLS_METADATA = [
    {
        "name": "ingest_document",
        "description": "Parse an HTML architecture document and store it for assessment. Provide either 'html' (raw HTML string) or 'path' (file path within ARCHGUARD_DOCUMENT_ROOT). Returns document_id and section outline.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "Raw HTML content of the architecture document"},
                "path": {"type": "string", "description": "File path relative to the document root (ARCHGUARD_DOCUMENT_ROOT, default: the project root)"},
                "source": {"type": "string", "description": "Optional label for document origin (e.g. filename)"},
            },
        },
    },
    {
        "name": "list_scoring_profiles",
        "description": "List all available scoring profiles (e.g. waf-checklist-v1, waf-pillar-v1, waf-pillar-keyword-v1) and the default profile.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "list_criteria_groups",
        "description": "List the pillars and perspectives scored by a profile, along with their weights and whether they are optional.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile_id": {"type": "string", "description": "Optional profile identifier to query"},
            },
        },
    },
    {
        "name": "get_criteria",
        "description": "Retrieve the knowledge-graph criteria, summaries, and principles expected for a specific pillar or perspective.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "group_id": {"type": "string", "description": "Pillar identifier (e.g. sec-4 for Operational Excellence, sec-5 for Security)"},
                "profile_id": {"type": "string", "description": "Optional profile identifier"},
            },
            "required": ["group_id"],
        },
    },
    {
        "name": "score_document",
        "description": "Perform a full Well-Architected assessment on an ingested document. Computes overall score (0-100), individual pillar scores, gaps, and top recommendations. Caches the result.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {"type": "string", "description": "Handle returned by ingest_document"},
                "groups": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional subset of group IDs to evaluate (defaults to all six pillars)",
                },
                "profile_id": {"type": "string", "description": "Scoring profile ID (e.g. waf-checklist-v1 or waf-pillar-v1)"},
                "include_details": {"type": "boolean", "description": "Include granular criterion results in output"},
            },
            "required": ["document_id"],
        },
    },
    {
        "name": "assess_group",
        "description": "Retrieve detailed scores, verbatim evidence quotes, and gaps for a single pillar or perspective on an assessed document.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {"type": "string", "description": "Handle returned by ingest_document"},
                "group_id": {"type": "string", "description": "Pillar identifier (e.g. sec-5 for Security, sec-6 for Reliability)"},
                "profile_id": {"type": "string", "description": "Optional profile identifier"},
            },
            "required": ["document_id", "group_id"],
        },
    },
    {
        "name": "suggest_improvements",
        "description": "Get prioritized, actionable improvement recommendations for an assessed architecture document, optionally filtered by pillar.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {"type": "string", "description": "Handle returned by ingest_document"},
                "group_id": {"type": "string", "description": "Optional pillar ID to filter recommendations for"},
                "max_items": {"type": "integer", "description": "Maximum number of recommendations to return (default 10)"},
                "profile_id": {"type": "string", "description": "Optional profile identifier"},
            },
            "required": ["document_id"],
        },
    },
]


def handle_initialize(req_id: Any, params: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "result": {
            "protocolVersion": "2024-11-05",
            "capabilities": {
                "tools": {
                    "listChanged": False,
                }
            },
            "serverInfo": {
                "name": "archguard-aga",
                "version": "1.0.0",
            },
        },
    }


def handle_tools_list(req_id: Any, params: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "result": {
            "tools": _TOOLS_METADATA,
        },
    }


def handle_tools_call(req_id: Any, params: Dict[str, Any]) -> Dict[str, Any]:
    tool_name = params.get("name", "")
    args = params.get("arguments", {})

    known_tool_names = {t["name"] for t in _TOOLS_METADATA}
    if tool_name not in known_tool_names:
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {
                "code": -32601,
                "message": f"Method not found: unknown tool '{tool_name}'",
            },
        }

    try:
        tools_mod = get_tools_module()
        func = getattr(tools_mod, tool_name, None)
        if not func:
            raise ValueError(f"Tool function '{tool_name}' not implemented in assessment_tools")

        result = func(**args)
        content_text = json.dumps(result, indent=2)
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "content": [
                    {
                        "type": "text",
                        "text": content_text,
                    }
                ],
                "isError": False,
            },
        }
    except Exception as exc:
        logger.exception("Error executing tool %s: %s", tool_name, exc)
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "content": [
                    {
                        "type": "text",
                        "text": f"Error executing {tool_name}: {str(exc)}",
                    }
                ],
                "isError": True,
            },
        }


def process_message(line: str) -> Optional[Dict[str, Any]]:
    line = line.strip()
    if not line:
        return None
    try:
        data = json.loads(line)
    except json.JSONDecodeError as e:
        logger.error("Invalid JSON: %s", e)
        return {
            "jsonrpc": "2.0",
            "id": None,
            "error": {"code": -32700, "message": "Parse error"},
        }

    req_id = data.get("id")
    method = data.get("method")
    params = data.get("params", {})

    # Handle notifications (no id)
    if req_id is None and not method:
        return None
    if method == "notifications/initialized":
        logger.info("Client initialized connection")
        return None

    if method == "initialize":
        return handle_initialize(req_id, params)
    elif method == "tools/list":
        return handle_tools_list(req_id, params)
    elif method == "tools/call":
        return handle_tools_call(req_id, params)
    elif method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    else:
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }


def main():
    logger.info("Starting ArchGuard-AGA MCP Server...")
    for line in sys.stdin:
        resp = process_message(line)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
