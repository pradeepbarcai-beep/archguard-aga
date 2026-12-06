---
name: archguard-setup
description: Set up the ArchGuard runtime in the current project - Python environment for the engine, Neo4j and Gemini settings, the Neo4j WAF knowledge graph container and the archguard-aga MCP server. Use when ArchGuard is used for the first time, when the archguard-aga MCP server does not start, or when an ArchGuard tool reports that Neo4j or Gemini is not configured or not reachable.
---

# ArchGuard setup

ArchGuard needs: the APM CLI and package deployed to your harness, Python 3.11+, the engine dependencies, a graph database backend (Neo4j or embedded Kùzu), and Gemini access (an API key or Vertex AI). Run every command from the project root, which is also where the harness starts the MCP server.

## 1. Install the APM CLI and package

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

Deploy the ArchGuard package to your coding harness:

```bash
apm install https://assets.engine.capgemini.com/engine_pkuma125/archguard-aga.git --target claude
```

*Target options*: As declared in `apm.yml` (`targets:`), the supported harnesses are `claude` (Claude Code), `copilot` (GitHub Copilot), and `opencode` (OpenCode). You can change `--target` to another supported harness (e.g. `--target copilot` or `--target opencode`), or combine them (`--target claude,copilot`).

### Windows troubleshooting notes
- **Line Endings & Integrity Checks**: If `apm install` fails with `checkout ... does not match its commit`, Windows Git converted LF to CRLF line endings. The repository includes `.gitattributes` to enforce LF, but you can also set: `git config --global core.autocrlf false`.
- **OneDrive File Locking (`[WinError 145]`)**: Avoid installing inside OneDrive-synced directories (e.g. `OneDrive - ...\Documents`). OneDrive sync locks temporary files in `apm_modules\.apm-resolution-staging\`, preventing APM cleanup. Use a non-synced directory (e.g. `C:\Code\...`) or pause OneDrive sync. If a prior install failed, remove the leftover `apm_modules` directory before retrying: `Remove-Item -Recurse -Force apm_modules` (PowerShell) or `rmdir /s /q apm_modules` (CMD).

## 2. Create the Python environment

```bash
python3 <skills-dir>/archguard-setup/scripts/setup_env.py
```

`<skills-dir>` is where the harness keeps skills, for example `.claude/skills` (Claude Code) or
`.agents/skills` (Copilot, Cursor, Codex, OpenCode, Windsurf, Devin); in the ArchGuard repository it is `.apm/skills`. The script:

- creates `.archguard/venv` (git-ignored) and installs `waf-assess/scripts/requirements.txt`;
- links the engine (`waf-assess/scripts/archguard`) into that environment, so the MCP command
  `.archguard/venv/bin/python -m archguard.mcp_server` works in every harness;
- copies `.env.example` to `.env` in the project root if `.env` does not already exist.

Re-run it after `apm install` updates the package. On Windows the interpreter is
`.archguard\venv\Scripts\python.exe`; change the `archguard-aga` command in the harness MCP config
accordingly.

## 3. Configure the settings

Configure `.env` in the project root (created from `.env.example` by `setup_env.py`):

| Variable | Purpose |
|---|---|
| `ARCHGUARD_GRAPH_BACKEND` | Optional. Graph backend: `auto` (default), `kuzu` (zero-Docker embedded graph), or `neo4j`. |
| `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD`, `NEO4J_DATABASE` | Knowledge graph connection if using Neo4j (e.g. `bolt://127.0.0.1:7687`, `neo4j`, ..., `neo4j`). |
| `GOOGLE_API_KEY` | Gemini Developer API key. For Vertex AI set `GOOGLE_GENAI_USE_VERTEXAI=true`, `GOOGLE_CLOUD_PROJECT` and `GOOGLE_CLOUD_LOCATION` instead. |
| `ARCHGUARD_DOCUMENT_ROOT` | Optional. Folder that `ingest_document(path=...)` may read from (default: the project root). |
| `ARCHGUARD_SCORING_PROFILE` | Optional. Default profile file, for example `config/scoring/waf_checklist_v1.json`. |

Never write secret values into files that are committed, and never print them.

## 4. Verify setup and initialize database

Run the verification script from the project root:

```bash
.archguard/venv/bin/python <skills-dir>/archguard-setup/scripts/verify_setup.py
```

The script:
1. **Validates LLM access**: Verifies your Gemini API key or Vertex AI credentials.
2. **Initializes or verifies the graph**:
   - For **embedded Kùzu** (`kuzu` or fallback): Automatically creates the schema and populates all 1,083 WAF framework nodes into `.archguard/kuzu_db`.
   - For **Neo4j**: Verifies connection and node count (and automatically starts the container via `docker compose up -d --wait` if running in a repository clone with Docker).
3. **Safe diagnostics**: Never prints secrets or credentials.

Once verification outputs `[+] ArchGuard runtime verification successful!`, restart the harness (or reload its MCP servers) so it starts `archguard-aga`.

## 5. Verify the MCP server

Restart the harness (in Claude Code, restart `claude`; in VS Code / Cursor, run `Developer: Reload Window`).

### Verify within the harness (Claude Code)
Check that `archguard-aga` is connected:
```text
/mcp
```
Expected output:
```text
archguard-aga: connected (7 tools)
  - ingest_document
  - score_document
  - assess_group
  - get_criteria
  - suggest_improvements
  - list_scoring_profiles
  - list_criteria_groups
```

### Standalone CLI check (stdio JSON-RPC)
Optionally test the MCP server directly from terminal:
```bash
echo '{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}' | .archguard/venv/bin/python -m archguard.mcp_server
```
Expected response:
```json
{"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "2024-11-05", "capabilities": {"tools": {"listChanged": false}}, "serverInfo": {"name": "archguard-aga", "version": "1.0.0"}}}
```

Once verified, run an architecture assessment using the **`waf-assess`** skill (or the `/assess-architecture` slash command):
```text
/assess-architecture data/input-documents/samples/gcp-retail-platform-waf-aligned.html
```
or ask in natural language:
```text
Assess the architecture in data/input-documents/samples/gcp-retail-platform-waf-aligned.html using the waf-assess skill
```

## 6. References

- [references/setup-guide.md](references/setup-guide.md): In-depth runtime architecture, hybrid backend options (Neo4j and embedded Kùzu), and configuration reference.
- [references/troubleshooting.md](references/troubleshooting.md): Diagnosing environment, database, Gemini, and MCP server issues.
