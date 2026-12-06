# 01. System Architecture

## 1.1 Purpose and scope

ArchGuard-AGA assesses an **HTML architecture document** against the **Google Cloud Well-Architected Framework (WAF)** knowledge graph stored in Neo4j or embedded Kùzu. It returns:

- a score for each framework group (pillar or perspective) on a configurable scale (default 0–100);
- an overall score: a weighted roll-up of the groups whose kind is listed in `aggregation.include_kinds_in_overall` (default: pillars only);
- verified evidence quotes, gaps, and a rationale for each criterion;
- ranked improvement recommendations, plus an optional synthesised improvement plan.

**In scope:** an APM package (`apm.yml` + `.apm/`) with three skills, an agent, two prompts and a stdio MCP server, all backed by one Python engine (local, MCP-ready functions) that is shipped inside the `waf-assess` skill; a CLI and skill scripts. `apm install --target <harness>` deploys the package to Claude Code, Copilot, Cursor, Codex, OpenCode, Windsurf, Devin and other harnesses. Guardrails restrict assessments to Google Cloud architecture documents and the agent to software architecture topics.
**Out of scope (designed for, not built):** a custom UI, persistent assessment storage, authentication, a hosted (HTTP) MCP server, and multi-agent orchestration. The conversation itself is provided by the consumer's harness.

## 1.2 Design goals and constraints

| Goal / constraint | How it is met |
|---|---|
| The scoring mechanism must change easily, because the knowledge graph will be fine-tuned | All scoring behaviour is set in versioned JSON **scoring profiles**; strategies are selected by name through a **registry** |
| Usable from many agent harnesses | Everything ships as APM primitives under `.apm/`; the MCP server is declared once in `apm.yml` and APM writes each harness's configuration |
| Functions are MCP services | One tool module with JSON-only, typed, documented functions that import no agent framework or MCP library; `archguard/mcp_server.py` maps them to MCP tools |
| One code path for every client | The MCP server, the CLI and the skill scripts call the same functions in-process |
| Use the Gemini API efficiently | Gemini does the computation (structured, batched, cached); the harness's own model does the conversation; nothing deterministic is sent to the LLM |
| Keep the assistant on its task | Guardrail policy in `archguard/config/guardrails.json`: a deterministic Google Cloud document check in the tool layer (every entry point) and the topic scope and refusal in the agent and skill instructions |
| Stay responsive when Gemini is slow or overloaded | Pinned GA default model, streamed responses, configurable retries and timeouts, and an immediate error when a quota cannot recover by retrying |
| Harness-independent runtime | The archguard-setup skill creates `.archguard/venv` and links the deployed engine into it, so one MCP command works whichever skills folder the harness uses |

## 1.3 Architecture diagram (layers)

```mermaid
flowchart TB
    subgraph Clients["Client layer"]
        HARNESS["Agent harness<br/>(Claude Code, Copilot, Cursor, Codex, OpenCode, Windsurf, Devin)<br/>waf-assessor agent · waf-assess skill · prompts"]
        MCP["MCP server<br/>archguard/mcp_server.py (stdio JSON-RPC)"]
        CLI["CLI<br/>scoring/cli.py"]
        SCRIPTS["Skill scripts<br/>run_assessment.py · verify_evidence.py"]
        HARNESS --> MCP
        HARNESS -. "fallback" .-> SCRIPTS
    end

    subgraph Tools["Tool layer: MCP-ready contract"]
        TOOLS["assessment_tools.py<br/>ingest_document · list_scoring_profiles · list_criteria_groups<br/>get_criteria · score_document · assess_group · suggest_improvements"]
        STORE["store.py<br/>DocumentStore · ReportStore (in-memory LRU)"]
    end

    subgraph Core["Domain / scoring layer"]
        PARSER["ingestion/html_document.py<br/>parse_html · load_html"]
        GUARD["guardrails.py<br/>load_guardrails · check_google_cloud_document"]
        ENGINE["scoring/engine.py<br/>assess"]
        PROFILE["scoring/profile.py<br/>load_profile"]
        REG["scoring/registry.py"]
        EVAL["scoring/evaluators.py<br/>llm_rubric · hybrid · keyword · graph_checklist"]
        EVID["scoring/evidence.py"]
        AGG["scoring/aggregators.py<br/>weighted_mean · min_gate"]
        RECS["scoring/recommendations.py"]
        CRIT["graph/criteria.py · kuzu_provider.py<br/>neo4j_cypher · kuzu · processed_json"]
    end

    subgraph Infra["Integration layer"]
        GEM["scoring/gemini_client.py<br/>(only ArchGuard Gemini caller: streaming, retries, timeouts)"]
        NEO["graph/client.py · container.py · kuzu_provider.py<br/>Neo4j driver + Kùzu embedded engine"]
        SET["config/settings.py<br/>Settings · LLMSettings · AssessmentSettings · PACKAGE_DIR"]
    end

    subgraph External["External systems / Storage"]
        NEO4J[("Neo4j 5.26 (Docker / Remote)<br/>or embedded Kùzu .archguard/kuzu_db")]
        GEMINI(["Gemini API<br/>AI Studio or Vertex AI"])
        FILES[("Files<br/>bundled: archguard/config/scoring/*.json · guardrails.json<br/>workspace: .env · architecture documents · data/processed/*.json")]
    end

    CLI --> TOOLS
    MCP --> TOOLS
    SCRIPTS --> TOOLS
    TOOLS --> STORE
    TOOLS --> PARSER
    TOOLS --> GUARD
    GUARD --> FILES
    TOOLS --> ENGINE
    TOOLS --> PROFILE
    ENGINE --> REG
    REG --> EVAL
    REG --> AGG
    REG --> CRIT
    ENGINE --> EVID
    ENGINE --> RECS
    EVAL --> GEM
    RECS --> GEM
    CRIT --> NEO
    GEM --> GEMINI
    NEO --> NEO4J
    PROFILE --> FILES
    CRIT --> FILES
    PARSER --> FILES
    GEM --> SET
    NEO --> SET
    TOOLS --> SET

```

**Dependency rule:** a layer depends only on the layers below it. `tools/` and everything beneath it contain no agent-framework or MCP imports; the MCP server is a thin, dependency-free JSON-RPC adapter over `tools/`. Module paths below are relative to `.apm/skills/waf-assess/scripts/archguard/`.

## 1.4 Components and responsibilities

| Component | Module | Responsibility | Uses an LLM |
|---|---|---|---|
| APM primitives | `.apm/skills/*/SKILL.md`, `.apm/agents/waf-assessor.agent.md`, `.apm/prompts/*.prompt.md` | Instructions the harness loads: workflow, presentation, topic scope and refusal, setup and graph maintenance | The harness model |
| MCP server | `mcp_server.py` | stdio JSON-RPC 2.0 (`initialize`, `tools/list`, `tools/call`, `ping`); tool schemas; maps tool errors to `isError` results | No |
| Setup scripts | `.apm/skills/archguard-setup/scripts/` | `setup_env.py` creates `.archguard/venv`, installs requirements, copies `.env.example`, and writes `archguard.pth`; `verify_setup.py` checks Gemini settings, Neo4j, and Kùzu initialization | No |
| CLI and skill scripts | `scoring/cli.py`, `waf-assess/scripts/*.py`, `waf-knowledge-graph/scripts/*.py` | Parse arguments, call the tools or ingestion modules, print or save results | No |
| Tool contract | `tools/assessment_tools.py` | Public JSON API; profile resolution; report caching; compact report serialisation (a per-principle view for checklist profiles); applies the Google Cloud document policy in `ingest_document`; loads the guardrail policy (reloaded when the file changes) | No |
| Guardrails | `guardrails.py` | Parse and validate `config/guardrails.json`; deterministic Google Cloud document check (whole-word marker matching) | No |
| Stores | `tools/store.py` | Thread-safe in-memory LRU stores (50 documents, 200 reports) | No |
| HTML parser | `ingestion/html_document.py` | Split HTML into sections; turn tables and images into text; derive a content-based document ID; restrict file paths to the document root | No |
| Criteria providers | `graph/criteria.py`, `graph/kuzu_provider.py` | Turn graph content into generic `Criterion` records from Neo4j, embedded Kùzu, or processed JSON; compute the graph version hash | No |
| Scoring profile | `scoring/profile.py` | Load, merge (`extends`), validate and hash profiles | No |
| Registry | `scoring/registry.py` | Map strategy names to classes; factories; dynamic hybrid backend routing | No |
| Evaluators | `scoring/evaluators.py` | Assign rubric levels: `llm_rubric`, `hybrid`, `keyword`, `graph_checklist` | `llm_rubric`, `hybrid` and `graph_checklist` |
| Evidence policy | `scoring/evidence.py` | Verify quotes against the document; cap levels that lack evidence | No |
| Aggregators | `scoring/aggregators.py` | Combine weighted values: `weighted_mean`, `min_gate` | No |
| Recommendations | `scoring/recommendations.py` | Rank, deduplicate and limit suggestions; optional plan synthesis | Synthesis only |
| Engine | `scoring/engine.py` | Orchestrate criteria → evaluate → verify → aggregate → rank | No |
| Gemini client | `scoring/gemini_client.py` | The only Gemini caller: structured and JSON output, streaming, retries with backoff, quota fail-fast, per-call timeouts and thinking budget, context cache, token usage | Yes |
| Neo4j & Kùzu client | `graph/client.py`, `graph/container.py`, `graph/kuzu_provider.py` | Shared Neo4j driver with readiness checks; embedded Kùzu database engine with automatic schema & data loading | No |
| Settings | `config/settings.py` | Validated settings from the environment and workspace `.env` (Neo4j, Kùzu, graph backend selection, Gemini backend, model, retries, timeout, streaming, assessment and guardrail paths); bundled resources resolved from `PACKAGE_DIR`, workspace paths from the working directory; Gemini settings load lazily | No |

## 1.5 Module map

```
apm.yml                          manifest; dependencies.mcp declares the archguard-aga stdio server
.apm/
  skills/
    waf-assess/
      SKILL.md · references/     workflow; scoring-profiles.md, report-format.md, guardrails.md, prompt-templates/
      scripts/
        requirements.txt         engine runtime dependencies
        mcp_server.py · run_assessment.py · verify_evidence.py
        archguard/               the engine (namespace packages, no __init__.py)
          config/
            settings.py          Settings, LLMSettings, AssessmentSettings, PACKAGE_DIR, workspace_path, get_*_settings
            scoring/
              waf_pillar_v1.json           default profile (llm_rubric, neo4j_cypher)
              waf_pillar_keyword_v1.json   extends default; keyword evaluator (no LLM)
              waf_pillar_single_call_v1.json  extends default; batch=single_call (smoke test)
              waf_checklist_v1.json        graph_checklist; one criterion per WAF recommendation, one call
            guardrails.json      topic guard (scope, refusal, classifier settings) and Google Cloud document policy
          guardrails.py          guardrail policy model, loader and Google Cloud document check
          mcp_server.py          stdio JSON-RPC MCP server over tools/assessment_tools.py
          graph/        client.py · container.py · criteria.py · kuzu_provider.py
          ingestion/    neo4j_loader.py · kg_extraction.py · html_document.py
          scoring/      models.py · profile.py · registry.py · evaluators.py · evidence.py
                        aggregators.py · recommendations.py · engine.py · gemini_client.py
                        llm_schemas.py · cli.py
          tools/        store.py · assessment_tools.py
    archguard-setup/   SKILL.md · scripts/setup_env.py · scripts/verify_setup.py
    waf-knowledge-graph/  SKILL.md · scripts/extract_graph.py · scripts/load_graph.py
                       references/gcp_waf_toc.txt · references/kg-extraction-prompt.md
  agents/waf-assessor.agent.md   reviewer persona, scope and refusal
  prompts/                       assess-architecture.prompt.md · waf-improvements.prompt.md
  mcp/mcp.json                   reference MCP configuration (manual setups, catalog type detection)
data/                            repository only
  architecture-documents/        gcp_well_architected_framework.html (extraction source)
  processed/gcp_well_architected_framework_NN_*.json   section graph files loaded into Neo4j
  input-documents/samples/       9 HTML samples, expected_alignment.json
  reports/                       CLI output (git-ignored)
docker/neo4j/                    repository only
  Dockerfile · seed-entrypoint.sh  Neo4j image that seeds an empty data volume from the dump
  backups/neo4j.dump             committed dump of the full section graph
tests/                           repository only; unittest suite; fixtures/test_profile.json, fixtures/graphs/test_graph.json
```

Only `.apm/` is installed into consumer projects. Engine packages are namespace packages (no `__init__.py`); `tests/__init__.py` puts the engine folder on `sys.path`.

## 1.6 Deployment view (consumer project)

```mermaid
flowchart LR
    subgraph Project["Consumer project (any harness)"]
        H["Agent harness<br/>Claude Code · Copilot · Cursor · Codex · OpenCode · Windsurf · Devin"]
        SK[("Skills folder<br/>.claude/skills/ or .agents/skills/<br/>waf-assess (engine) · archguard-setup · waf-knowledge-graph")]
        subgraph Venv[".archguard/venv (created by setup_env.py)"]
            M["MCP server process<br/>python -m archguard.mcp_server"]
            PTH["archguard.pth → skills/waf-assess/scripts"]
        end
        FS[("Workspace files<br/>.env · architecture documents")]
    end
    subgraph Repo["Clone of the ArchGuard repository"]
        subgraph Docker["Docker"]
            N["archguard-neo4j<br/>archguard-neo4j:5.26.33 (neo4j:5.26.33-community + seed entrypoint)<br/>bolt 7687 · http 7474"]
            V[("volumes<br/>archguard_neo4j_data/logs")]
            B[("bind mount /backups<br/>docker/neo4j/backups/neo4j.dump")]
        end
    end
    G1(["generativelanguage.googleapis.com<br/>(AI Studio, API key)"])
    G2(["&lt;location&gt;-aiplatform.googleapis.com<br/>(Vertex AI, ADC)"])

    H -- "stdio JSON-RPC (config written by apm install)" --> M
    H -. "reads SKILL.md, agent, prompts" .-> SK
    PTH -. "import archguard" .-> SK
    M -- bolt --> N
    N --- V
    B -. "seed when the data volume is empty" .-> N
    M --- FS
    M -- HTTPS --> G1
    M -. or .-> G2
```

- `apm install` copies the skills, agent and prompts into the harness folders and writes the `archguard-aga` server from `apm.yml` into each harness's MCP configuration. The command `.archguard/venv/bin/python -m archguard.mcp_server` is the same for every harness because `archguard.pth` points at whichever skills folder the engine landed in.
- The harness starts the server with the project root as working directory: that is where `.env`, the document root (default) and relative paths are resolved. Secrets reach the server as `${VAR}` references in the MCP configuration.
- Each server process has its own in-memory stores and caches. They are not shared between processes or kept across restarts.
- The Gemini endpoint is chosen by the google-genai SDK from `GOOGLE_GENAI_USE_VERTEXAI` and `GOOGLE_CLOUD_LOCATION`; there is no URI in ArchGuard code (see [06](06-llm-integration.md)).
- Neo4j readiness is checked once per criteria provider instance (`ensure_ready()` on first use). The MCP configuration sets `ARCHGUARD_SKIP_DOCKER_CHECK=1`; in the repository the CLI can start the compose service itself (`ARCHGUARD_COMPOSE_FILE`, default `./docker-compose.yml`).
- On first start with an empty `archguard_neo4j_data` volume, `seed-entrypoint.sh` loads `docker/neo4j/backups/neo4j.dump` (the full section graph) with `neo4j-admin database load`, so a fresh checkout has the graph without running the loader. `scripts/neo4j_dump.sh` refreshes the dump and `scripts/neo4j_reset.sh` reseeds.
- The default model is the pinned `gemini-2.5-flash`. Moving aliases such as `gemini-flash-latest` were avoided after one resolved to a slow preview model with a 20 requests/day Free Tier quota (see [06](06-llm-integration.md)).

## 1.7 Technology stack

| Concern | Technology | Version (pinned) |
|---|---|---|
| Language | Python | 3.11+ (developed on 3.12) |
| Packaging and distribution | APM (Agent Package Manager) | `apm.yml` + `.apm/` primitives; consumers run `apm install --target` |
| Tool protocol | MCP over stdio (JSON-RPC 2.0, protocol `2024-11-05`) | built in, no MCP library |
| Knowledge graph | Neo4j Community (Docker / Remote) or Kùzu (embedded in-process) | 5.26.33 (Neo4j driver `neo4j>=5,<7`); `kuzu>=0.11.0` |
| HTML parsing | BeautifulSoup (stdlib `html.parser`) | `beautifulsoup4==4.15.0` |
| LLM SDK | google-genai | `2.34.0` |
| Structured output schemas | pydantic (a google-genai dependency) | used only in `scoring/llm_schemas.py` |
| Tests | `unittest`, `unittest.mock` | stdlib |

## 1.8 Key design decisions

| ID | Decision | Rationale | Alternatives considered |
|---|---|---|---|
| D1 | Scoring is configured by JSON profiles, with strategies chosen by name | The graph and scoring rules will change; config changes need no code release | Hard-coded pillars and weights (rejected) |
| D2 | Generic `Criterion` model (`kind`, `group_id`) | Pillar-level today; principle- or recommendation-level after fine-tuning, with no model change | A pillar-specific model (rejected) |
| D3 | Gemini via google-genai inside the evaluators; the conversation belongs to the harness | Scores must be reproducible and independent of the client and its model | Scoring by the harness model (rejected: extra turns, variance, coupling); an ADK agent with its own UI (removed: a harness-neutral package replaces it) |
| D4 | Evidence verification, aggregation and ranking are deterministic Python | Prevents hallucinated evidence from raising scores; the same evaluator output always gives the same score | LLM-computed totals (rejected) |
| D5 | Single tool contract (`assessment_tools`) with handles (`document_id`) | Small payloads; one code path for MCP, the CLI and the skill scripts | Separate CLI and server logic (rejected) |
| D6 | Content-hash document IDs; reports cached by `(document_id, profile_hash, graph_version, groups)` | Follow-up questions cost no extra LLM calls; a graph or profile change invalidates the cache automatically | No caching, or time-based expiry |
| D7 | Documents are ingested by path (`ingest_document(path=...)`), restricted to the document root | The (possibly large) HTML is read by the server, not pasted through the harness model | Pasting HTML into the conversation (still supported with `html=...`) |
| D8 | Parallel Gemini calls run in a thread pool | Works whether or not the caller already runs an event loop (`asyncio.run` would fail inside one) | asyncio |
| D9 | Lazy LLM settings (`lru_cache` getters) | Neo4j-only commands and the keyword profile need no Gemini credentials | Import-time validation |
| D10 | The Google Cloud document policy is a deterministic marker check inside `ingest_document` | Applies at every entry point (MCP, CLI, skill scripts) with no LLM cost or variance; the reason lists the detected services | An LLM classifier (rejected: cost, variance); a check in the agent only (rejected: the CLI would bypass it) |
| D11 | The topic scope and fixed refusal are enforced through the agent and skill instructions, taken from `topic_guard` in `guardrails.json` | Harnesses do not offer a portable pre-model hook; the instruction text is checked against the policy by a test. The classifier settings and `ScopeDecisionOut` stay available for a harness that supports a pre-model callback | The former ADK `before_model_callback` classifier (removed with the ADK agent) |
| D12 | Streamed generation, configurable retries and timeouts, and fail-fast on unrecoverable 429 | Long generations are not cut off by idle connections; transient overload is absorbed; a daily quota or a long reset is reported at once instead of after minutes of silent retries | Fixed 4 retries (previous); retrying every 429 (rejected: up to about 2.5 minutes wasted per call) |
| D13 | Pinned GA model default (`gemini-2.5-flash`) | Reproducible scores and predictable latency | `gemini-flash-latest` (rejected: resolved to a preview model with about 60–85 s to the first token on the Free Tier) |
| D14 | Hybrid graph backend (`auto`, `neo4j`, `kuzu`) with embedded Kùzu fallback | Allows evaluation on restricted enterprise workstations, air-gapped systems, and CI pipelines where Docker and databases cannot be installed | Hard dependency on Neo4j Docker container (rejected) |
| D14 | Distribute as an APM package (skills, agent, prompts, MCP in `apm.yml`) | One source for every harness; `apm install --target` writes each harness's native files and MCP config | A framework-specific agent (ADK, removed); per-harness copies (rejected: drift) |
| D15 | The engine is vendored in the `waf-assess` skill and linked into `.archguard/venv` with a `.pth` file | No Python package publishing; the skill folder location differs per harness (`.claude/skills` vs `.agents/skills`), the `.pth` makes the MCP command identical everywhere | A pip/uvx-installable package (rejected for now: needs a package index or git install); a Docker image for the server |
