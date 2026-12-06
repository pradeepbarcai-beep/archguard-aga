# ArchGuard Setup Troubleshooting Guide

Common issues and solutions when setting up and running ArchGuard across different environments.

---

## 1. Environment and Runtime Issues

### Issue: `ModuleNotFoundError: No module named 'archguard'`
- **Cause**: The virtual environment does not have `archguard.pth` pointing to the engine directory, or commands are being executed with the system Python instead of `.archguard/venv/bin/python`.
- **Solution**:
  1. Re-run `python3 <skills-dir>/archguard-setup/scripts/setup_env.py`.
  2. Confirm that `.archguard/venv/lib/python*/site-packages/archguard.pth` exists and points to `<skills-dir>/waf-assess/scripts`.
  3. Ensure all scripts and MCP commands use `.archguard/venv/bin/python`.

### Issue: Python Version Incompatibility
- **Cause**: Python version is older than 3.11 (e.g. Python 3.10). `google-genai` and modern type annotations require 3.11+.
- **Solution**: Install Python 3.11 or Python 3.12, and run `python3.12 <skills-dir>/archguard-setup/scripts/setup_env.py`.

---

## 2. Graph Backend & Database Issues

### Issue: Restricted Machine / Docker and Neo4j Cannot Be Installed
- **Cause**: Organization policy prohibits running Docker Compose or local database services.
- **Solution**: Switch to the zero-dependency embedded **Kùzu** backend:
  ```env
  ARCHGUARD_GRAPH_BACKEND=kuzu
  ```
  Kùzu runs completely in-process within Python with no daemon, background service, or root privilege requirements.

### Issue: `Neo4j: NOT reachable at bolt://...`
- **Cause**: Neo4j container is not running, or ports 7687 (Bolt) / 7474 (HTTP) are blocked.
- **Solution**:
  1. If running locally with Docker: `docker compose up -d --wait`.
  2. If using a shared remote Neo4j: verify network access to the remote host and ensure `ARCHGUARD_SKIP_DOCKER_CHECK=1` is set.
  3. Or simply switch to `ARCHGUARD_GRAPH_BACKEND=kuzu`.

### Issue: `Neo4j is empty: load the knowledge graph`
- **Cause**: The Neo4j instance started without loading the WAF database dump.
- **Solution**:
  - Run the seed script: `docker compose down -v && docker compose up -d --wait`.
  - Alternatively, use the `waf-knowledge-graph` skill to load the framework files into Neo4j:
    ```bash
    .archguard/venv/bin/python <skills-dir>/waf-knowledge-graph/scripts/load_graph.py
    ```

---

## 3. Gemini / LLM Issues

### Issue: `Gemini: not configured (...)`
- **Cause**: `GOOGLE_API_KEY` is unset or empty.
- **Solution**:
  - Provide a valid API key in `.env` or export `GOOGLE_API_KEY=AIza...`.
  - For offline assessments, you can evaluate architecture designs without Gemini using the offline keyword profile:
    ```bash
    --profile waf-pillar-keyword-v1
    ```

### Issue: HTTP 429 / Quota Exhaustion
- **Cause**: Google Gemini free tier rate limits reached.
- **Solution**:
  - The engine has automatic exponential backoff retry.
  - Avoid `*-latest` aliases; ArchGuard pins `gemini-2.5-flash` for high throughput and consistent quotas.

---

## 4. MCP Server Startup Issues

### Issue: MCP Server Times Out or Claude Cannot Connect
- **Cause**: Harness is attempting to run `.archguard/venv/bin/python` before `setup_env.py` was executed.
- **Solution**:
  1. Run `python3 <skills-dir>/archguard-setup/scripts/setup_env.py`.
  2. Verify JSON-RPC initialize response:
     ```bash
     echo '{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}' | .archguard/venv/bin/python -m archguard.mcp_server
     ```
  3. Restart Claude Code or reload MCP servers in your editor.

---

## 5. Windows Installation Issues (APM & OneDrive)

### Issue: `Failed to download dependency ... checkout ... does not match its commit`
- **Cause**: Windows Git defaults to `core.autocrlf = true`, which converts LF line endings (`\n`) to CRLF (`\r\n`) upon checking out text files (e.g. `data/processed/*.json`). APM checks that disk contents match the committed Git blob hashes, and refuses the candidate if line endings were mutated.
- **Solution**:
  1. The repository includes `.gitattributes` to enforce `eol=lf`.
  2. You can also explicitly disable Git CRLF conversion globally on Windows:
     ```cmd
     git config --global core.autocrlf false
     ```

### Issue: `[WinError 145] The directory is not empty: '...apm_modules\.apm-resolution-staging\...'`
- **Cause**: The project is located in a OneDrive-synced folder (e.g., `OneDrive - ...\Documents\Code`). OneDrive background sync immediately locks downloaded files in `apm_modules/.apm-resolution-staging/`, blocking APM from cleaning up staging directories.
- **Solution**:
  1. Relocate your code directory outside of OneDrive (e.g., `C:\Code\` or `C:\Users\<user>\Code\`), or temporarily pause OneDrive sync.
  2. If an install fails, close any open terminals or explorer windows and clean up the failed staging directory before retrying:
     - PowerShell: `Remove-Item -Recurse -Force apm_modules`
     - Command Prompt: `rmdir /s /q apm_modules`
