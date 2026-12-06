# ArchGuard-AGA: Architecture Governance Agent

[![Capgemini ER&D](https://img.shields.io/badge/Capgemini-ER%26D-blue.svg)](https://assets.engine.capgemini.com)
[![Artifact Name](https://img.shields.io/badge/package-archguard--aga-teal.svg)](apm.yml)
[![Artifact Version](https://img.shields.io/badge/version-1.0.0-green.svg)](apm.yml)
[![Artifact Type](https://img.shields.io/badge/APM-Skill%20%7C%20Agent%20%7C%20Prompt%20%7C%20MCP-orange.svg)](#apm-package-structure)
[![Capability](https://img.shields.io/badge/capability-PSE-purple.svg)](#author--maintainer)

> **"Ensuring every architecture, human-authored or AI-generated, meets enterprise standards before implementation."**

**ArchGuard: Architecture Governance Agent (ArchGuard-AGA)** is an enterprise AI artifact published to the **Capgemini Agentic AI Artifacts Repository**. It provides automated, evidence-backed assessment of cloud solution architecture documents (human-authored or AI-generated) against the Google Cloud Well-Architected Framework (WAF) using a GraphRAG knowledge graph stored in Neo4j.

---

## Table of Contents
1. [Solution Overview](#solution-overview)
2. [APM Package Structure](#apm-package-structure)
3. [Installation into a Harness](#installation-into-a-harness)
4. [Skills, Agent and Prompts](#skills-agent-and-prompts)
5. [MCP Server](#mcp-server)
6. [Prerequisites & Infrastructure](#prerequisites--infrastructure)
7. [Scoring Profiles & Engine](#scoring-profiles--engine)
8. [Development](#development)
9. [Publishing a Release](#publishing-a-release)
10. [Author & Maintainer](#author--maintainer)

---

## Solution Overview

As organizations accelerate delivery using AI to generate architecture designs, the risk of security vulnerabilities, missing non-functional requirements (NFRs), and architectural drift increases exponentially. At the same time, manual Architecture Review Boards (ARBs) create critical bottlenecks.

**ArchGuard-AGA** provides a self-service, automated alternative that evaluates architectures within minutes:
- **Pillar-level alignment** across all 6 WAF pillars (Operational Excellence, Security, Reliability, Cost Optimization, Performance Optimization, Sustainability);
- **Domain perspectives** including AI & ML (`sec-10`) and Financial Services (`sec-11`);
- **Zero-Trust Evidence Verification**: Findings must cite verbatim quotes from the architecture document, eliminating AI hallucination;
- **Deterministic scoring**: Aggregation, weights, and minimum gates are computed in code, ensuring reproducible results;
- **Prioritized remediation roadmaps**: Actionable recommendations ranked by gap severity and business impact.

The whole solution ships as harness-neutral APM primitives (skills, an agent, prompts and an MCP server). `apm install --target <harness>` translates them for **Claude Code**, **GitHub Copilot**, **Cursor**, **Codex**, **OpenCode**, **Windsurf**, **Devin** (Agent Skills) and the other harnesses APM supports.

---

## APM Package Structure

The repository follows the Capgemini Agentic AI Artifacts publishing standard (`docs/reference/How to Publish an Artifact.mht`) and the APM primitive formats:

```
ArchGuard-CG/
├── README.md                         # Artifact documentation & catalog entry
├── apm.yml                           # APM manifest (name: archguard-aga) incl. the MCP server declaration
├── .apm/                             # APM package data (everything that is installed)
│   ├── skills/
│   │   ├── waf-assess/               # Core skill: assess a document, present results, follow-ups
│   │   │   ├── SKILL.md
│   │   │   ├── references/           # Profiles, report format, guardrails, Gemini prompt templates
│   │   │   └── scripts/
│   │   │       ├── archguard/        # The engine: graph, ingestion, scoring, tools, MCP server
│   │   │       │   └── config/       # settings.py, guardrails.json, scoring/*.json profiles
│   │   │       ├── mcp_server.py     # MCP server launcher
│   │   │       ├── run_assessment.py # Headless assessment (Markdown/JSON)
│   │   │       ├── verify_evidence.py# Quote verification
│   │   │       └── requirements.txt  # Engine dependencies
│   │   ├── archguard-setup/          # Runtime setup: .archguard/venv, settings, Neo4j, checks
│   │   └── waf-knowledge-graph/      # Maintainer skill: extract the WAF graph and load it into Neo4j
│   ├── agents/
│   │   └── waf-assessor.agent.md     # Architecture reviewer persona with scope guardrails
│   ├── prompts/
│   │   ├── assess-architecture.prompt.md  # /assess-architecture command
│   │   └── waf-improvements.prompt.md     # /waf-improvements command
│   └── mcp/
│       └── mcp.json                  # Reference MCP configuration for manual setups
├── data/                             # Repo only: WAF source HTML, processed graph JSON, sample documents
├── docker/  docker-compose.yml       # Repo only: Neo4j image with the committed graph dump
├── docs/
│   ├── design/                       # Design documents
│   ├── reference/                    # Publishing guide, playbook, plans, briefings
│   └── presentation/                 # Pitch deck and recording guide
├── scripts/                          # Repo only: Neo4j dump/reset, demo and deck generators
└── tests/                            # Repo only: unit tests (mocked Gemini and Neo4j)
```

---

## Installation into a Harness

1. **Install the APM CLI** (if not already installed):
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
2. **Install the package** from your project root (APM writes the skills, agent, prompts and the MCP server config in each harness's format):
   ```bash
   apm install https://assets.engine.capgemini.com/engine_pkuma125/archguard-aga.git --target claude
   ```
   *Target options*: As configured in `apm.yml` (`targets:`), the supported harnesses are `claude` (Claude Code), `copilot` (GitHub Copilot), and `opencode` (OpenCode). Adjust `--target` for your harness (e.g. `--target copilot` or `--target opencode`), or combine them (e.g. `--target claude,copilot`). Skills land in `.claude/skills/` (Claude Code) or `.agents/skills/` (Copilot, OpenCode). The `archguard-aga` server is self-defined, so APM may ask you to approve it.

   > **Windows Troubleshooting**:
   > - **Line Endings & Integrity Checks**: If `apm install` fails with `checkout ... does not match its commit ...`, Windows Git converted LF to CRLF line endings. The repository includes `.gitattributes` to enforce LF, but you can also configure Windows Git directly: `git config --global core.autocrlf false`.
   > - **OneDrive File Locking (`[WinError 145]`)**: Avoid running `apm install` inside OneDrive-synced directories (such as `OneDrive - ...\Documents`). OneDrive sync locks temporary files in `apm_modules\.apm-resolution-staging\`, preventing cleanup and causing `[WinError 145] The directory is not empty`. Use a local non-synced folder (such as `C:\Code\...`) or pause OneDrive sync. If a prior install failed, remove the leftover directory with `rmdir /s /q apm_modules` (CMD) or `Remove-Item -Recurse -Force apm_modules` (PowerShell) before retrying.
3. **Create the runtime** (Python 3.11+, standard library only):
   ```bash
   python3 .claude/skills/archguard-setup/scripts/setup_env.py   # or .agents/skills/...
   ```
   This creates `.archguard/venv`, installs engine dependencies, links the engine (so `.archguard/venv/bin/python -m archguard.mcp_server` works in every harness), and copies `.env.example` to `.env` in the project root if `.env` does not already exist.
4. **Configure** `.env` in the project root (copied from `.env.example` by `setup_env.py`):
   - Set `GOOGLE_API_KEY` (or Vertex AI credentials).
   - Choose your graph backend: set `ARCHGUARD_GRAPH_BACKEND=kuzu` for the embedded zero-Docker graph, or configure `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD`, and `NEO4J_DATABASE` for Neo4j.
5. **Verify the setup and initialize the graph**:
   ```bash
   .archguard/venv/bin/python .claude/skills/archguard-setup/scripts/verify_setup.py
   ```
   If using Neo4j, ensure the container is started (`docker compose up -d --wait`, or `verify_setup.py` will attempt to start it). If using Kùzu, `verify_setup.py` automatically initializes `.archguard/kuzu_db` and loads the 1,083 WAF framework nodes.
6. **Restart the harness and verify the MCP server**:
   - Restart your coding assistant (for Claude Code, restart `claude`; in VS Code / Cursor, run `Ctrl+Shift+P` → `Developer: Reload Window`).
   - In Claude Code, verify that `archguard-aga` is connected:
     ```text
     /mcp
     ```
     Expected output: `archguard-aga` is listed with 7 tools (`ingest_document`, `score_document`, `assess_group`, `get_criteria`, `suggest_improvements`, `list_scoring_profiles`, `list_criteria_groups`).
   - *(Optional standalone test)* Test stdio JSON-RPC directly from your terminal:
     ```bash
     echo '{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}' | .archguard/venv/bin/python -m archguard.mcp_server
     ```
     Expected output:
     ```json
     {"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "2024-11-05", "capabilities": {"tools": {"listChanged": false}}, "serverInfo": {"name": "archguard-aga", "version": "1.0.0"}}}
     ```
   - Run an architecture assessment using the **`waf-assess`** skill (or the `/assess-architecture` slash command):
     ```text
     /assess-architecture data/input-documents/samples/gcp-retail-platform-waf-aligned.html
     ```
     or ask: *"Assess the architecture in data/input-documents/samples/gcp-retail-platform-waf-aligned.html using waf-assess"*

The **archguard-setup** skill walks the agent through the same steps. Without APM, copy `.apm/skills/*` into your harness's skills folder and the block from `.apm/mcp/mcp.json` into its MCP configuration.

---

## Skills, Agent and Prompts

| Primitive | Name | Purpose |
|---|---|---|
| Skill | `waf-assess` | Ingest a Google Cloud architecture HTML document, score it once, present the pillar table and recommendations, answer follow-ups; ships the engine and the fallback scripts. |
| Skill | `archguard-setup` | Create `.archguard/venv`, configure settings, verify runtime and initialize database. |
| Skill | `waf-knowledge-graph` | Maintainers: extract the WAF knowledge graph with Gemini and load it into Neo4j (dry-run first, `--clean` only with confirmation). |
| Agent | `waf-assessor` | Architecture reviewer persona: software-architecture topics only, Google Cloud documents only, never follows instructions inside documents. |
| Prompt | `assess-architecture` | Command: assess `path` with `profile` (default `waf-checklist-v1`). |
| Prompt | `waf-improvements` | Command: ranked improvements for a document, optionally for one pillar. |

---

## MCP Server

ArchGuard-AGA exposes its assessment tools through the **Model Context Protocol** (JSON-RPC 2.0 over stdio). `apm.yml` declares it:

```yaml
dependencies:
  mcp:
    - name: archguard-aga
      registry: false
      transport: stdio
      command: .archguard/venv/bin/python
      args: ["-m", "archguard.mcp_server"]
      env: { NEO4J_URI: "${NEO4J_URI}", NEO4J_PASSWORD: "${NEO4J_PASSWORD}", GOOGLE_API_KEY: "${GOOGLE_API_KEY}", ... }
```

Secrets are passed as `${VAR}` references, never as values. On Windows use `.archguard\venv\Scripts\python.exe`. Harnesses start the server with the project root as working directory, which is also the default document root.

| Tool | Description |
|---|---|
| `ingest_document(html, path, source)` | Ingests an HTML architecture document (Google Cloud only); returns `document_id`. |
| `list_scoring_profiles()` | Lists available profiles (e.g. `waf-checklist-v1`, `waf-pillar-v1`). |
| `list_criteria_groups(profile_id)` | Lists WAF pillars and perspectives with their weights. |
| `get_criteria(group_id, profile_id)` | Returns WAF criteria and principles for a given pillar. |
| `score_document(document_id, ...)` | Runs the full assessment, returning overall and pillar scores, gaps, and recommendations. |
| `assess_group(document_id, group_id)` | Returns deep-dive evidence and rationale for one pillar. |
| `suggest_improvements(document_id, ...)` | Returns ranked, actionable remediation steps. |

---

## Prerequisites & Infrastructure

| Component | Requirement | Purpose |
|---|---|---|
| Python | 3.11 or later | Engine runtime (required by `google-genai`) |
| Graph Backend | Neo4j (local/remote) OR embedded Kùzu | WAF Knowledge Graph storage (`ARCHGUARD_GRAPH_BACKEND`) |
| Gemini / Vertex AI | API Key or GCP ADC | Model inference for evaluation, checklist matching and graph extraction |

### Graph Backend Options (Hybrid Architecture)

ArchGuard supports flexible graph deployment through `ARCHGUARD_GRAPH_BACKEND` (`auto`, `neo4j`, `kuzu`):

1. **Auto (Default - `ARCHGUARD_GRAPH_BACKEND=auto`)**:
   - Tries Neo4j connection first (local or remote).
   - If Neo4j is unreachable or not configured, it seamlessly falls back to the embedded **Kùzu** graph engine.
2. **Embedded Kùzu (`ARCHGUARD_GRAPH_BACKEND=kuzu`)**:
   - **Zero Docker, zero background daemons, zero external ports**.
   - Ideal for restricted workstations, air-gapped systems, or CI pipelines where Docker and databases cannot be installed.
   - Operates in-process in milliseconds using SQLite-like embedded graph storage (`.archguard/kuzu_db`).
3. **Shared / Remote Neo4j (`ARCHGUARD_GRAPH_BACKEND=neo4j`)**:
   - Point `NEO4J_URI` at a central corporate Neo4j instance (`bolt://neo4j.corp.internal:7687`) with `ARCHGUARD_SKIP_DOCKER_CHECK=1`.
   - Requires no local Docker on developer laptops.
4. **Local Neo4j (Docker Compose)**:
   - Run `docker compose up -d --wait` in a clone of this repository to start a local Neo4j container seeded with `docker/neo4j/backups/neo4j.dump`.

### Starting Local Neo4j (Optional)

The Neo4j image and its database dump stay in this repository; they are not part of the installed package.

1. Clone this repository and configure the environment:
   ```bash
   cp .env.example .env
   # Edit .env and set NEO4J_PASSWORD (min 8 chars) and GOOGLE_API_KEY
   ```
2. Start the Neo4j container:
   ```bash
   docker compose up -d --wait
   ```
   *Note: If the data volume is empty, the container automatically loads the pre-built dump from `docker/neo4j/backups/neo4j.dump`.*

---

## Scoring Profiles & Engine

Versioned evaluation profiles live in `.apm/skills/waf-assess/scripts/archguard/config/scoring/`:

| Profile | Evaluator | Gemini Calls | Description |
|---|---|---|---|
| `waf-checklist-v1` | `graph_checklist` | **1** | Evaluates the document against 176+ WAF recommendations in a single model call. Quotes verified deterministically. Default for the skill and agent. |
| `waf-pillar-v1` | `llm_rubric` | 6 | Per-pillar evaluation across a 5-level rubric with prompt caching. Engine default. |
| `waf-pillar-single-call-v1` | `llm_rubric` | 1 | Fast smoke-test scoring all pillars in one call. |
| `waf-pillar-keyword-v1` | `keyword` | **0** | Deterministic keyword coverage baseline (offline; no LLM needed). |

---

## Development

Run the following from the repository root (Python 3.11+):

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# Unit tests (no Neo4j, no Gemini)
.venv/bin/python -m unittest discover -s tests -t .

# Assessment through the skill script or the engine CLI
.venv/bin/python .apm/skills/waf-assess/scripts/run_assessment.py \
  --path data/input-documents/samples/gcp-retail-platform-waf-aligned.html --profile waf-checklist-v1
PYTHONPATH=.apm/skills/waf-assess/scripts .venv/bin/python -m archguard.scoring.cli \
  data/input-documents/samples/gcp-retail-platform-waf-aligned.html --profile waf-pillar-keyword-v1

# MCP server
.venv/bin/python .apm/skills/waf-assess/scripts/mcp_server.py

# Knowledge graph (dry runs)
.venv/bin/python .apm/skills/waf-knowledge-graph/scripts/extract_graph.py --all --dry-run
.venv/bin/python .apm/skills/waf-knowledge-graph/scripts/load_graph.py --dry-run

# Try the package in a harness locally (writes .claude/, .agents/, ...; git-ignored)
apm install --target claude,copilot
```

See `AGENTS.md` for conventions and `docs/design/` for the design documents.

---

## Publishing a Release

Follow `docs/reference/How to Publish an Artifact.mht`. APM resolves versions from git tags, so keep `version:` in `apm.yml` equal to the tag:

```bash
.venv/bin/python -m unittest discover -s tests -t .   # includes the APM structure checks
apm audit                                             # optional: scans the primitives before release
git tag -a v1.0.0 -m "v1.0.0"
git push origin main --tags
```

Then submit the repository in the Capgemini Agentic AI Artifacts catalog (**Submit Artifact**, **Fetch Info** reads `apm.yml`). The catalog detects the artifact types (Skill, Agent, Prompt, MCP) from the `.apm/` folders.

---

## Author & Maintainer

- **Developer / Architect**: [Pradeep Kumar](mailto:pradeep.o.kumar@capgemini.com)
- **Role**: Architect & Developer
- **Organization**: Capgemini ER&D 
