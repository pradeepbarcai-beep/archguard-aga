# ArchGuard Setup & Environment Guide

This guide details how to configure and verify the ArchGuard runtime environment in a consumer project after running `apm install`.

---

## 1. Runtime Architecture

ArchGuard uses a split execution model:
- **Package Deployment**: APM deploys skills, agents, prompts, and MCP configurations into your harness's configuration directory (e.g., `.claude/` or `.agents/`).
- **Python Engine**: Shipped inside `waf-assess/scripts/archguard/`, the engine contains the scoring logic, graph queries, guardrails, and MCP server.
- **Isolated Virtual Environment**: Created by `setup_env.py` at `.archguard/venv/` in your project root, isolating engine dependencies (`neo4j`, `httpx`, `beautifulsoup4`, `pydantic`, `google-genai`) without polluting your main project environment.
- **MCP Server**: Stdio JSON-RPC server (`archguard-aga`) launched by Claude Code or other harnesses using `.archguard/venv/bin/python -m archguard.mcp_server`.

---

## 2. Step-by-Step Setup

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
| `NEO4J_URI` | Bolt connection URI to the Neo4j knowledge graph | `bolt://127.0.0.1:7687` |
| `NEO4J_USERNAME` | Neo4j authentication user | `neo4j` |
| `NEO4J_PASSWORD` | Neo4j authentication password | `testpassword123` |
| `NEO4J_DATABASE` | Neo4j database name containing the WAF graph | `neo4j` |
| `GOOGLE_API_KEY` | Google Gemini API key (for LLM evaluations) | `AIzaSy...` |
| `ARCHGUARD_SKIP_DOCKER_CHECK` | Skip Docker daemon checks if connecting to existing DB | `1` |

#### Vertex AI Alternative:
To use Google Cloud Vertex AI instead of an API key:
```env
GOOGLE_GENAI_USE_VERTEXAI=true
GOOGLE_CLOUD_PROJECT=your-gcp-project-id
GOOGLE_CLOUD_LOCATION=us-central1
```

### Step C: Neo4j Knowledge Graph Service
ArchGuard requires a running Neo4j instance loaded with the Google Cloud Well-Architected Framework knowledge graph:
- In the ArchGuard source repository:
  ```bash
  docker compose up -d --wait
  ```
- The container loads the pre-seeded dump (`docker/neo4j/backups/neo4j.dump`) containing over 1,000 framework nodes (pillars, principles, recommendations, checklist items).

### Step D: Connection Diagnostics
Run the connection check script to confirm that both Neo4j and Gemini are operational:
```bash
.archguard/venv/bin/python <skills-dir>/archguard-setup/scripts/check_connection.py
```
Expected output:
```text
Gemini: OK (Gemini API key, model gemini-2.5-flash)
Neo4j: OK (bolt://127.0.0.1:7687, database neo4j, 1083 nodes)
```
