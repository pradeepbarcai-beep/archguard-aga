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

### Step A: Install APM CLI & Deploy Package
Install the APM CLI (if not already installed):
```bash
# macOS / Linux
curl -sSL https://aka.ms/apm-unix | sh

# Windows (PowerShell)
irm https://aka.ms/apm-windows | iex
```
Verify installation:
```bash
apm --version
```
Then deploy the ArchGuard package to your coding harness from the project root:
```bash
apm install https://assets.engine.capgemini.com/engine_pkuma125/archguard-aga.git --target claude
```
*Target options*: Supported targets in `apm.yml` are `claude` (Claude Code), `copilot` (GitHub Copilot), and `opencode` (OpenCode). You can specify `--target copilot` or `--target opencode` as needed.

> **Windows Troubleshooting**:
> - If `apm install` fails with `checkout ... does not match its commit`, disable Git CRLF conversion: `git config --global core.autocrlf false`.
> - If installing on Windows inside a OneDrive folder, OneDrive file locking can cause `[WinError 145] The directory is not empty` on staging cleanup. Use a non-synced folder (e.g. `C:\Code\...`) or pause OneDrive sync, and remove any leftover `apm_modules` before retrying.

### Step B: Initialize the Python Environment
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
5. Copies `.env.example` to `.env` in the project root if `.env` does not already exist.

### Step C: Configure Environment Variables
Configure the generated `.env` file at the project root (or set environment variables):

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

### Step D: Verification and Database Initialization
Run the verification script to confirm that Gemini is operational and initialize/verify the database:
```bash
.archguard/venv/bin/python <skills-dir>/archguard-setup/scripts/verify_setup.py
```
Expected output with Neo4j:
```text
============================================================
  ArchGuard Runtime & Database Verification
============================================================
[+] LLM: OK (Gemini API key, model: gemini-2.5-flash)
[+] Neo4j: OK (bolt://127.0.0.1:7687, database: neo4j, 1083 nodes)

[+] ArchGuard runtime verification successful! The environment is ready.
```
Expected output with embedded Kùzu:
```text
============================================================
  ArchGuard Runtime & Database Verification
============================================================
[+] LLM: OK (Gemini API key, model: gemini-2.5-flash)
[+] Graph backend: Kùzu embedded (verified at .archguard/kuzu_db, 1083 nodes)

[+] ArchGuard runtime verification successful! The environment is ready.
```

### Step E: Verify MCP Server Connection
Restart your coding harness (e.g. restart `claude`, or reload the VS Code/Cursor window).

1. In Claude Code, run:
   ```text
   /mcp
   ```
   Confirm `archguard-aga` is connected with its 7 tools (`ingest_document`, `score_document`, etc.).

2. Alternatively, test the JSON-RPC stdio server from the command line:
   ```bash
   echo '{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}' | .archguard/venv/bin/python -m archguard.mcp_server
   ```
   Expected response:
   ```json
   {"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "2024-11-05", "capabilities": {"tools": {"listChanged": false}}, "serverInfo": {"name": "archguard-aga", "version": "1.0.0"}}}
   ```

3. Run an assessment using the **`waf-assess`** skill or `/assess-architecture` slash command:
   ```text
   /assess-architecture data/input-documents/samples/gcp-retail-platform-waf-aligned.html
   ```
