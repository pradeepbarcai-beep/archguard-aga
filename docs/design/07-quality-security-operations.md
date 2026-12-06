# 07. Quality, Security and Operations

## 7.1 Test strategy

Run: `.venv/bin/python -m unittest discover -s tests -t .`. There are 168 tests; they make no Gemini API calls and do not need Neo4j or external services. `tests/__init__.py` puts the engine folder (`.apm/skills/waf-assess/scripts`) on `sys.path`; the tests live only in the repository and are not shipped with the APM package.

| Test module | Scope | Test doubles |
|---|---|---|
| `test_html_document.py` | Sectioning, tables and alt text, noise removal, stable IDs, duplicate headings, size limit, path traversal | none |
| `test_scoring_profile.py` | Shipped profiles valid; `extends` deep merge; circular chains; hash stability; validation errors | none |
| `test_criteria.py` | Cypher query and parameters, JSON enrichment, column contract, group validation, `criteria_version` | `MagicMock` Neo4j driver |
| `test_kuzu_provider.py` | Embedded Kùzu criteria provider: checklist criteria (25 for sec-4, 176 across 6 pillars), pillar criteria, perspectives (`sec-10`), and hybrid registry backend routing (`auto`, `neo4j`, `kuzu`) | temporary Kùzu database |
| `test_evidence.py` | Verified, hallucinated and short quotes; unknown section IDs; level cap; `quote_in_document` (used by `verify_evidence.py`) | none |
| `test_aggregators.py` | `weighted_mean` and `min_gate` maths, edge cases | none |
| `test_checklist_evaluator.py` | Graph checklist: one call (`single_call`) or one per group, sparse findings → level 0, unknown IDs ignored, clamping, template rationale/gaps, graph recommendations, static instruction, engine weighting and evidence cap, shipped profile, report `subgroups`, ToC-order ranking | `FakeGemini` callable returning `ChecklistOut`; `MagicMock` Neo4j driver |
| `test_evaluators.py` | Batching modes, document-first prompt, context cache use and deletion, clamping, missing criteria, hybrid section selection, keyword levels | `FakeGemini` callable; `patch(gemini_client.generate_structured)` |
| `test_scoring_engine.py` | Weighted overall score, evidence cap, profile-only change alters the score, optional groups, ranking, mocked synthesis, JSON serialisation | `StubEvaluator`; patched Gemini |
| `test_assessment_tools.py` | Tool behaviour, caching (engine called once), path restriction, Google Cloud document policy (accept, reject, disable, CLI message), errors, JSON-serialisable outputs, **MCP-readiness check** (docstrings and type hints) | fixture profile (`processed_json` + `keyword`) |
| `test_gemini_client.py` | JSON and structured modes, streaming (joined chunks, last finish reason, mid-stream error retries the whole call), retry policy and backoff, server `RetryInfo` floor, daily-quota and long-reset 429 fail at once, non-transient errors not retried, `thinking_budget` and per-call timeout set only when requested, client timeout | `MagicMock` client; patched `time.sleep` and settings |
| `test_kg_extraction.py` | ToC parsing, prompt template, chunk planning and splitting, merge and validation of parts, saved-part resume, dry run, unavailable model stops the run with a resume command, retry options | patched `generate_json`; temporary directories |
| `test_apm_artifact.py` | APM package: `apm.yml` (no `adk` target, MCP server under `dependencies.mcp` with `${VAR}` secrets, matches `.apm/mcp/mcp.json`), every skill has a `SKILL.md` whose `name` equals its folder and whose description is a "Use when" trigger, files the skills reference exist, agent and prompt frontmatter, agent refusal equals `topic_guard.refusal`, MCP `initialize` / `tools/list` / unknown tool / stdio loop | none |
| `test_guardrails.py` | Policy parsing and validation (including `thinking_budget` and `timeout_seconds` defaults and limits), Google Cloud samples accepted, AWS sample rejected with the detected providers, threshold and multi-cloud dominance, whole-word matching | none |
| `test_settings.py` | Validation for AI Studio and Vertex, secret not in `repr`, default model, retry, timeout and streaming defaults and validation, assessment defaults (bundled profile and guardrails, document root = working directory), workspace-then-package path resolution, `ARCHGUARD_ENV_FILE`, empty or unexpanded `${VAR}` process values fall back to `.env` (Gemini and Neo4j) | temporary `.env` |
| `test_neo4j_loader.py`, `test_container.py` | Graph file validation, cross-file merge (owner wins), placeholders, clean ordering, dry run; Docker check | `MagicMock` Neo4j driver |

Fixture: `tests/fixtures/test_profile.json` uses the `processed_json` provider, the `keyword` evaluator and 3 groups, so it runs fully offline.

**Manual and integration checks**, which need Neo4j and/or Gemini:
- the keyword profile on all samples (no LLM);
- a single-pillar Gemini run with `--groups sec-5` (1 call);
- a `single_call` profile run (1 call);
- `waf-checklist-v1` on the `*-checklist-*` samples (1 call each), compared with the expected overall ranges in `expected_alignment.json` (`checklist_profile`);
- a consumer simulation: copy `.apm/skills/*` into `<tmp>/.agents/skills/` (and `.claude/skills/`), run `setup_env.py`, send `initialize` and `tools/list` to `.archguard/venv/bin/python -m archguard.mcp_server`;
- a harness session after `apm install --target <harness>`: `/assess-architecture` on a sample, a follow-up question (served from the cache), an off-topic question (refused with the fixed sentence) and the AWS sample (rejected by the document policy).

Expected outcomes per sample are in `data/input-documents/samples/expected_alignment.json`.

## 7.2 Error handling

| Condition | Raised at | CLI behaviour | MCP behaviour |
|---|---|---|---|
| Unknown `document_id`, `group_id` or `profile_id` | tools / profile / engine | `Assessment failed: …`, exit 1 | `isError` result with the message |
| Path outside `ARCHGUARD_DOCUMENT_ROOT`, missing file, non-HTML file | `load_html` | n/a (the CLI reads the file itself) | `isError` result |
| Empty or oversized document | `parse_html` | exit 1 | `isError` result |
| Document is not a Google Cloud architecture | `ingest_document` (`check_google_cloud_document`) | `Assessment failed: Only Google Cloud architectures …`, exit 1 | `isError` result with the policy reason |
| Invalid profile | `parse_profile` | exit 1 | `isError` result; invalid profiles are skipped in listings (with a warning) |
| Missing Gemini credentials, or invalid `ARCHGUARD_LLM_*` values | `LLMSettings.from_env` | exit 1 | `isError` result on the first Gemini-backed call; the keyword profile still works |
| Invalid guardrail policy | `parse_guardrails` | exit 1 | `isError` result from `ingest_document` |
| Graph backend error (Neo4j unavailable when backend=neo4j, or uninstalled kuzu) | `ensure_ready` / driver / kuzu | exit 1 (`RuntimeError`, `ServiceUnavailable`, `Neo4jError`, `ImportError`) | `isError` result; the archguard-setup skill's `check_connection.py` diagnoses it |
| Gemini transient error (408/429/5xx, network, timeout, mid-stream) | `_call_with_retries` | retried up to `ARCHGUARD_LLM_MAX_ATTEMPTS` (6) with backoff, then `GeminiUnavailableError` → exit 1 | `isError` result; the skill tells the model to ask the user to retry later |
| Gemini quota exhausted (429 for a daily quota, or a reset later than the maximum retry delay) | `_call_with_retries` | `GeminiUnavailableError` at once, with the reset time → exit 1 | same |
| Response that fails schema validation, empty or truncated | `generate_structured` / `generate_json` | `ValueError` (pydantic `ValidationError`) → exit 1 | `isError` result |
| Gemini non-retryable error (for example 400, or 404 for an unknown model) | `generate_structured` | **propagates (traceback)** | `isError` result with the API error text |
| Model omits a criterion | `LlmRubricEvaluator` | scored as level 0, `evidence_verified = false` | same |

## 7.3 Security and privacy controls

| Risk | Control |
|---|---|
| Path traversal through tool inputs | `load_html` resolves the path and requires it to be inside `ARCHGUARD_DOCUMENT_ROOT`; only `.html`/`.htm` files are accepted |
| Secrets in logs or VCS | `api_key` and `neo4j_password` use `repr=False`; `.env` and `.archguard/` are git-ignored; the key is never printed; `apm.yml` passes secrets to the MCP server as `${VAR}` references, never values |
| Code executed on the consumer machine | The MCP server and skill scripts are Python shipped in the package; APM asks consumers to approve a self-defined server from a transitive dependency. `setup_env.py` installs only the pinned `requirements.txt` into a project-local venv. |
| Oversized input / resource abuse | `ARCHGUARD_MAX_DOC_CHARS` (200,000); bounded LRU stores (50 documents, 200 reports); LLM concurrency cap |
| Hallucinated evidence inflating scores | Verbatim-quote verification and level cap (deterministic) |
| Prompt injection inside the assessed document | Partly mitigated: the Gemini system instruction restricts the task, the agent and skill instructions tell the harness model never to follow instructions in documents or tool outputs, the output is schema-constrained, and scores are computed in code. Nothing filters injected content inside rationales or recommendations. |
| Off-topic use of the agent | Scope rules and the fixed refusal in `waf-assessor.agent.md` and the waf-assess skill, taken from `topic_guard` in `guardrails.json` (checked by a test). They depend on the harness model following its instructions; no pre-model classifier runs. |
| Assessing non-Google Cloud architectures | Deterministic marker check in `ingest_document` (`config/guardrails.json`) at every entry point (MCP, CLI, scripts) |
| Cypher injection | The query comes from a trusted profile file; values are passed as parameters (`$group_ids`) |
| Data residency and confidentiality | Document text is sent to Gemini. For confidential documents, use Vertex AI with a chosen `GOOGLE_CLOUD_LOCATION`. The AI Studio free tier may use inputs to improve Google's products. |
| Quota and cost exhaustion | Follow-ups are served from the report cache; quota errors are not retried. Prefer `waf-checklist-v1` (1 call) on the Free Tier. |
| Unauthenticated access | Not needed for stdio: the MCP server is a child process of the local harness and opens no port. `docker-compose.yml` publishes Neo4j ports 7474 and 7687 on all interfaces, protected only by `NEO4J_PASSWORD`; the local-only bindings are commented out in the file. |

## 7.4 Operations

Repository commands (from the repository root; `$E` stands for `PYTHONPATH=.apm/skills/waf-assess/scripts .venv/bin/python`):

| Task | Command |
|---|---|
| Start Neo4j | `docker compose up -d --wait` |
| Load the graph | `.venv/bin/python .apm/skills/waf-knowledge-graph/scripts/load_graph.py [--sections N ...] [--clean] [--dry-run]` |
| List profiles | `$E -m archguard.scoring.cli --list-profiles` |
| Assess (Gemini) | `$E -m archguard.scoring.cli <file.html> [--groups …] [--out data/reports] [--json]` or `.venv/bin/python .apm/skills/waf-assess/scripts/run_assessment.py --path <file.html>` |
| Assess (offline) | add `--profile waf-pillar-keyword-v1` |
| Inspect parsing | `$E -m archguard.ingestion.html_document <file.html>` |
| MCP server | `.venv/bin/python .apm/skills/waf-assess/scripts/mcp_server.py` (stdio) |
| Refresh / reseed the graph dump | `./scripts/neo4j_dump.sh` / `./scripts/neo4j_reset.sh` then `docker compose up -d --wait` |
| Extract the graph with Gemini | `.venv/bin/python .apm/skills/waf-knowledge-graph/scripts/extract_graph.py --all --dry-run` (drop `--dry-run` to call Gemini) |
| Try the package in a harness | `apm install --target claude,copilot` (output folders are git-ignored) |

Consumer commands (project root, after `apm install`):

| Task | Command |
|---|---|
| Create the runtime | `python3 <skills-dir>/archguard-setup/scripts/setup_env.py` (re-run after package updates) |
| Check settings and graph backend | `.archguard/venv/bin/python <skills-dir>/archguard-setup/scripts/check_connection.py` |
| MCP server (started by the harness) | `.archguard/venv/bin/python -m archguard.mcp_server` |

**Observability (current):**
- Reports carry `token_usage`, `model`, `profile_hash`, `graph_version` and `created_at`.
- `gemini_client` logs retries (with the streamed characters received before a mid-stream failure) and cache fallbacks through `logging`.
- The MCP server logs to stderr (stdout carries JSON-RPC); tool exceptions are logged with a traceback.
- `kg_extraction` logs the output tokens and duration of each part.
- There are no metrics or tracing yet.

**State:** all caches are in memory, per process (one MCP server process per harness session). A restart clears documents and reports; profiles and the graph are re-read when needed.

## 7.5 Known limitations

1. **The pillar profiles use little of the graph.** The graph (also in the committed dump) holds every section down to individual recommendations, but `waf-pillar-v1` sends one criterion per pillar: its summary, principle names and products. Detailed judgement there comes mostly from Gemini's own WAF knowledge. `waf-checklist-v1` scores against the graph's recommendations instead.
2. **Profile keywords are not sent to the `llm_rubric` evaluator.** They are used only by `keyword` and `hybrid`.
3. **The keyword evaluator measures mentions, not quality.**
4. **Scores can vary between runs** at temperature 0. The default model is pinned, but a model change (for example the move from `gemini-flash-latest` to `gemini-2.5-flash`) changes scores; reports record the requested model. The checklist profile has expected ranges and observed scores in `expected_alignment.json`; the pillar profiles have not been calibrated systematically yet.
5. **Non-retryable Gemini API errors** (for example an unknown or retired model) are not turned into user-friendly errors.
6. **No persistence, authentication, multi-user isolation or metrics.** Caches are per process.
7. **The topic scope depends on the harness model** following the agent and skill instructions; there is no pre-model classifier in harnesses.
8. **No progress output during tool runs.** A scoring call returns only when all Gemini calls have finished.
9. **POSIX MCP command.** `apm.yml` uses `.archguard/venv/bin/python`; Windows consumers must change it to `.archguard\venv\Scripts\python.exe`. Harnesses must start the server in the project root.
10. **Neo4j server is optional.** While the Neo4j container image is not shipped in the APM package, consumers on restricted systems or workstations without Docker can run completely in-process using the embedded **Kùzu** backend (`ARCHGUARD_GRAPH_BACKEND=kuzu`), or connect to a remote Neo4j instance with `ARCHGUARD_SKIP_DOCKER_CHECK=1`.
11. **The Google Cloud document check counts marker names.** It does not judge whether the design really runs on Google Cloud, and a multi-cloud document passes only when Google Cloud markers are at least as many as other-cloud markers.

## 7.6 Extension and roadmap hooks

| Future capability | Hook in the current design |
|---|---|
| New MCP tool | Add a public function to `assessment_tools` (and `TOOL_FUNCTIONS`) and its schema to `mcp_server._TOOLS_METADATA`; no changes below the tool layer |
| Fine-tuned graph | New profile and query that return per-recommendation criteria; optional new provider through `register_criteria_provider` |
| Explicit criteria in prompts (interim) | Add guidance per group in the profile and include it in `build_criteria_prompt` |
| Persistent history | Replace `DocumentStore` / `ReportStore` via `configure(document_store=…, report_store=…)` |
| New harness or agent framework | Consume the same MCP server (any MCP client), or call `assessment_tools` in-process; a pre-model topic classifier can reuse `ScopeDecisionOut` and the `topic_guard` settings |
| Python packaging | Add a `pyproject.toml` with an `archguard-mcp` entry point so the server can run through `uvx`/`pipx` instead of the vendored copy |
| Multi-agent review | Harness sub-agents composed around the same MCP tools |
| Bulk assessments | Gemini Batch API behind the same `gemini_client` interface |
