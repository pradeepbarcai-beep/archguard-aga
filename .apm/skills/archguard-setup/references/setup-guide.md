# ArchGuard Setup & Environment Guide

This guide details how to configure and verify the ArchGuard runtime environment in a consumer project after running `apm install`.

---

## 1. Runtime Architecture

ArchGuard uses a split execution model:
- **Package Deployment**: APM deploys skills, agents, prompts, and MCP configurations into your harness's configuration directory (e.g., `.claude/` or `.agents/`).
- **Python Engine**: Shipped inside `waf-assess/scripts/archguard/`, the engine contains the scoring logic, graph queries, guardrails, and MCP server.
- **Isolated Virtual Environment**: Created by `setup_env.py` at `.archguard/venv/` in your project root, isolating engine dependencies (`neo4j`, `kuzu`, `httpx`, `beautifulsoup4`, `pydantic`, `google-genai`) without polluting your main project environment.
- **MCP Server**: Stdio JSON-RPC server (`archguard-aga`) launched by Claude Code or other harnesses using `.archguard/venv/bin/python -m archguard.mcp_server`.

---

## 2. Graph Backend Options (Hybrid Architecture)

ArchGuard supports flexible graph deployment through `ARCHGUARD_GRAPH_BACKEND` (`auto`, `neo4j`, `kuzu`):

### Option A: Embedded Kùzu (`ARCHGUARD_GRAPH_BACKEND=kuzu`)
- **Zero Docker, zero background daemons, zero external open ports**.
- Required for restricted workstations or air-gapped systems where Docker and local databases cannot be installed.
- Operates in-process using SQLite-like embedded graph storage at `.archguard/kuzu_db`.
- Automatically populates from `data/processed/*.json` on first run in ~1 second.

### Option B: Remote / Shared Neo4j (`ARCHGUARD_GRAPH_BACKEND=neo4j`)
- Connects to an existing central Neo4j instance inside your corporate VPC.
- Set `NEO4J_URI=bolt://neo4j.corp.internal:7687` and `ARCHGUARD_SKIP_DOCKER_CHECK=1`.
- No local Docker or database installation needed on developer workstations.

### Option C: Local Neo4j Container (`docker compose up -d --wait`)
- Standard developer workflow in a clone of the ArchGuard repository using Docker Compose.

---

## 3. Step-by-Step Setup

### Step A: Initialize the Python Environment
From the project root:
```bash
python3 <skills-dir>/archguard-setup/scripts/setup_env.py
```
*(Where `<skills-dir>` is `.claude/skills` for Claude Code or `.agents/skills` for standard harnesses)*

This script:
1. Verifies Python 3.11+ is available.
2. Creates `.archguard/venv` with `pip`.
3. Installs requirements from `waf-assess/scripts/requirements.txt`.
4. Writes an `archguard.pth` path link into `.archguard/venv/lib/python3.X/site-packages/` pointing to the deployed engine.

### Step B: Configure Environment Variables
Set the following variables in your shell or in a `.env` file at the project root:

| Variable | Description | Example |
|---|---|---|
| `ARCHGUARD_GRAPH_BACKEND` | Graph engine selection: `auto`, `neo4j`, or `kuzu` | `auto` |
| `ARCHGUARD_KUZU_DB_PATH` | Storage location for embedded Kùzu graph | `.archguard/kuzu_db` |
| `NEO4J_URI` | Bolt connection URI to Neo4j (if using Neo4j) | `bolt://127.0.0.1:7687` |
| `NEO4J_USERNAME` | Neo4j authentication user | `neo4j` |
| `NEO4J_PASSWORD` | Neo4j authentication password | `testpassword123` |
| `NEO4J_DATABASE` | Neo4j database name containing the WAF graph | `neo4j` |
| `GOOGLE_API_KEY` | Google Gemini API key (for LLM evaluations) | `AIzaSy...` |
| `ARCHGUARD_SKIP_DOCKER_CHECK` | Skip Docker daemon checks if connecting to remote DB | `1` |

#### Vertex AI Alternative:
To use Google Cloud Vertex AI instead of an API key:
```env
GOOGLE_GENAI_USE_VERTEXAI=true
GOOGLE_CLOUD_PROJECT=your-gcp-project-id
GOOGLE_CLOUD_LOCATION=us-central1
```

### Step C: Connection Diagnostics
Run the connection check script to confirm that the graph backend and Gemini are operational:
```bash
.archguard/venv/bin/python <skills-dir>/archguard-setup/scripts/check_connection.py
```
Expected output with Neo4j:
```text
Gemini: OK (Gemini API key, model gemini-2.5-flash)
Neo4j: OK (bolt://127.0.0.1:7687, database neo4j, 1083 nodes)
```
Expected output with embedded Kùzu:
```text
Gemini: OK (Gemini API key, model gemini-2.5-flash)
Graph backend: Kùzu embedded (path: .archguard/kuzu_db, 1083 nodes)
```
