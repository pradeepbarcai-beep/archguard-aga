---
name: archguard-setup
description: Set up the ArchGuard runtime in the current project - Python environment for the engine, Neo4j and Gemini settings, the Neo4j WAF knowledge graph container and the archguard-aga MCP server. Use when ArchGuard is used for the first time, when the archguard-aga MCP server does not start, or when an ArchGuard tool reports that Neo4j or Gemini is not configured or not reachable.
---

# ArchGuard setup

ArchGuard needs four things: Python 3.11+, the engine dependencies, a Neo4j database that holds the
Well-Architected Framework knowledge graph, and Gemini access (an API key or Vertex AI). Run every
command from the project root, which is also where the harness starts the MCP server.

## 1. Create the Python environment

```bash
python3 <skills-dir>/archguard-setup/scripts/setup_env.py
```

`<skills-dir>` is where the harness keeps skills, for example `.claude/skills` (Claude Code) or
`.agents/skills` (Copilot, Cursor, Codex, OpenCode, Windsurf, Devin); in the ArchGuard repository it is `.apm/skills`. The script:

- creates `.archguard/venv` (git-ignored) and installs `waf-assess/scripts/requirements.txt`;
- links the engine (`waf-assess/scripts/archguard`) into that environment, so the MCP command
  `.archguard/venv/bin/python -m archguard.mcp_server` works in every harness.

Re-run it after `apm install` updates the package. On Windows the interpreter is
`.archguard\venv\Scripts\python.exe`; change the `archguard-aga` command in the harness MCP config
accordingly.

## 2. Configure the settings

Set these as environment variables (the MCP config passes them through as `${VAR}` references) or
in a `.env` file in the project root (`ARCHGUARD_ENV_FILE` selects another file):

| Variable | Purpose |
|---|---|
| `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD`, `NEO4J_DATABASE` | Knowledge graph connection, for example `bolt://127.0.0.1:7687`, `neo4j`, ..., `neo4j`. |
| `GOOGLE_API_KEY` | Gemini Developer API key. For Vertex AI set `GOOGLE_GENAI_USE_VERTEXAI=true`, `GOOGLE_CLOUD_PROJECT` and `GOOGLE_CLOUD_LOCATION` instead. |
| `ARCHGUARD_DOCUMENT_ROOT` | Optional. Folder that `ingest_document(path=...)` may read from (default: the project root). |
| `ARCHGUARD_SCORING_PROFILE` | Optional. Default profile file, for example `config/scoring/waf_checklist_v1.json`. |

Never write secret values into files that are committed, and never print them.

## 3. Start Neo4j with the knowledge graph

The Neo4j image, its seed script and the database dump are kept in the ArchGuard repository (they are
not part of the installed package). In a clone of that repository:

```bash
cp .env.example .env        # set NEO4J_PASSWORD (at least 8 characters)
docker compose up -d --wait # first start loads docker/neo4j/backups/neo4j.dump
```

Point `NEO4J_URI` at it (`bolt://127.0.0.1:7687` on the same machine). An existing Neo4j works too if
the graph was loaded with the **waf-knowledge-graph** skill.

## 4. Check and restart

```bash
.archguard/venv/bin/python <skills-dir>/archguard-setup/scripts/check_connection.py
```

It reports whether Gemini is configured and whether Neo4j or embedded Kùzu is reachable and
contains the graph, without printing secrets. Then restart the harness (or reload its MCP
servers) so it starts `archguard-aga`.

## 5. References

- [references/setup-guide.md](references/setup-guide.md): In-depth runtime architecture, hybrid backend options (Neo4j and embedded Kùzu), and configuration reference.
- [references/troubleshooting.md](references/troubleshooting.md): Diagnosing environment, database, Gemini, and MCP server issues.
