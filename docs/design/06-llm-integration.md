# 06. LLM Integration

## 6.1 Model roles

| Role | Code | Model setting | When it runs | Output |
|---|---|---|---|---|
| Scoring | `LlmRubricEvaluator`, `HybridEvaluator` → `gemini_client.generate_structured` | `evaluator.model`, else `ARCHGUARD_MODEL` | Evaluator `llm_rubric` (default) or `hybrid` | `BatchAssessmentOut` |
| Checklist scoring | `GraphChecklistEvaluator` → `generate_structured` | `evaluator.model`, else `ARCHGUARD_MODEL` | Evaluator `graph_checklist` (`waf-checklist-v1`) | `ChecklistOut` (sparse findings) |
| Plan synthesis (optional) | `recommendations.synthesize_improvement_plan` → `generate_structured` | `ARCHGUARD_SYNTHESIS_MODEL` | `synthesize_plan = true` and the model is set | `ImprovementPlanOut` |
| Conversation | The consumer's harness (Claude Code, Copilot, Cursor, ...) with the `waf-assessor` agent / `waf-assess` skill | The harness's own model (not configured by ArchGuard) | Every user turn | MCP tool calls and answers |
| Topic classifier (optional, not wired) | `generate_structured(..., ScopeDecisionOut)` | `topic_guard.model` (`gemini-3.1-flash-lite`), else `ARCHGUARD_MODEL` | Only in a harness that adds a pre-model callback | `ScopeDecisionOut` |
| Knowledge-graph extraction (offline) | `kg_extraction` → `gemini_client.generate_json` | `--model`, else `ARCHGUARD_MODEL` | Only when the extraction command is run | Free-form graph JSON (truncation raises `ValueError`) |

No LLM is involved in parsing, criteria loading, evidence verification, aggregation, ranking or caching.

## 6.2 Backend and endpoint resolution

ArchGuard code contains **no model URI**. It passes a model name plus credentials, and the google-genai SDK derives the endpoint.

```mermaid
flowchart TD
    S["LLMSettings.from_env()"] --> V{GOOGLE_GENAI_USE_VERTEXAI}
    V -- false --> A["genai.Client(api_key=GOOGLE_API_KEY)"]
    A --> AE["https://generativelanguage.googleapis.com/ (v1beta)<br/>auth: API key"]
    V -- true --> B["genai.Client(vertexai=True, project, location)"]
    B --> L{GOOGLE_CLOUD_LOCATION}
    L -- regional, e.g. us-central1 --> BE1["https://us-central1-aiplatform.googleapis.com/ (v1beta1)"]
    L -- global --> BE2["https://aiplatform.googleapis.com/"]
    L -- multi-region --> BE3["https://aiplatform.&lt;location&gt;.rep.googleapis.com/"]
    BE1 --> ADC["auth: Application Default Credentials"]
    BE2 --> ADC
    BE3 --> ADC
```

- **Scoring, synthesis and graph extraction** use `gemini_client.get_client()`: one client per process, cached, with the `ARCHGUARD_LLM_TIMEOUT` timeout. A call can override the timeout with `timeout_seconds` (for example 15 s for a topic classifier).
- In a harness, these calls run inside the MCP server process, which receives `GOOGLE_API_KEY` (or the Vertex variables) through the `${VAR}` references in its MCP configuration or reads the workspace `.env`.

Endpoint mapping reference: `google/genai/_api_client.py` in the installed SDK (google-genai 2.34.0).

## 6.3 Model selection precedence

```
Scoring model    = profile.evaluator.model  →  ARCHGUARD_MODEL  →  "gemini-2.5-flash"
Synthesis model  = ARCHGUARD_SYNTHESIS_MODEL (no default; synthesis is skipped if unset)
Conversation     = chosen in the harness (outside ArchGuard)
Topic classifier = topic_guard.model (guardrails.json, "gemini-3.1-flash-lite")  →  ARCHGUARD_MODEL  (only if a harness wires it)
```

The default is a pinned GA model. Moving aliases such as `gemini-flash-latest` can resolve to a newer preview model. On the Free Tier, such a model was measured at about 60–85 s before the first token, with a quota of 20 requests per day. Pin an explicit model version for reproducible assessments. `AssessmentReport.model` records the model name that was **requested**.

## 6.4 Request composition (scoring)

| Part | Source | Stable across calls | Content |
|---|---|---|---|
| System instruction | `build_system_instruction(profile)` | yes (per profile) | Reviewer role; 5 rules (judge only the supplied criteria, use only what the document states, verbatim quotes with section IDs, flag other clouds, give actionable recommendations); the rubric levels |
| Content 1: document | `render_document(sections)` | yes (per document) | `ARCHITECTURE DOCUMENT:` followed by `[section_id] title` and the section text, for every section (`hybrid`: the selected sections only). Omitted when a context cache is used. |
| Content 2: criteria | `build_criteria_prompt(batch, profile)` | varies per batch | The instruction to return one assessment per `criterion_id` with at most `max_per_group` recommendations, plus a JSON list of `{criterion_id, group, title, framework_guidance}` |

The document goes **first** and the criteria **last**. This order maximises Gemini's prefix reuse (implicit caching), and it is also what makes the explicit cache possible.

`framework_guidance` is `Criterion.text`. With the default query, that is the pillar summary plus the names of its principles, followed by `Related framework entities: …` (the recommended Google Cloud products). The checklist profile (`graph_checklist`) uses `build_checklist_prompt` instead: the document, then the items grouped by pillar and principle, one line each as `- [criterion_id] title: text`, where the text is the recommendation summary plus `Products: …`.

## 6.5 Generation config (`gemini_client.generate_structured`)

| Parameter | Value |
|---|---|
| `temperature` | `profile.evaluator.temperature` (default 0.0); synthesis uses 0.2 |
| `response_mime_type` | `application/json` |
| `response_schema` | the pydantic class (`BatchAssessmentOut` / `ImprovementPlanOut`) |
| `system_instruction` | set, unless `cached_content` is used (the instruction is then inside the cache) |
| `cached_content` | the cache name, or `None` |
| `thinking_config` | `ThinkingConfig(thinking_budget=…)` only when the caller passes `thinking_budget` (no engine caller does; kept for an optional topic classifier, see `topic_guard.thinking_budget`); otherwise the model default |
| `http_options` | `HttpOptions(timeout=…)` only when the caller passes `timeout_seconds` (no engine caller does; `topic_guard.timeout_seconds` is 15 s); otherwise the client timeout |
| Streaming | `generate_content_stream` when `ARCHGUARD_LLM_STREAMING=true` (default); `generate_content` otherwise, or when the caller passes `stream=False` (no engine caller does) |
| Parsing | Streaming: the chunk texts are joined (thought parts are excluded by `chunk.text`) and validated with `schema.model_validate_json`. Single response: `response.parsed`, falling back to the text. An empty response raises `ValueError`. |
| Finish reason and usage | From the last chunk that carries them. `generate_json` raises `ValueError` on `MAX_TOKENS` (truncated output). |
| Retries | `ARCHGUARD_LLM_MAX_ATTEMPTS` (default 6) attempts on HTTP 408/429/500/502/503/504 and network errors, including timeouts and errors in the middle of a stream (the whole call is repeated). Backoff starts at `ARCHGUARD_LLM_RETRY_DELAY` (5 s), doubles with ±20% jitter, and is capped at `ARCHGUARD_LLM_MAX_RETRY_DELAY` (120 s); a server `RetryInfo` delay is a lower bound. A 429 for a daily quota (`quotaId` containing `PerDay`), or with a `RetryInfo` delay longer than the maximum retry delay, is not retried: `GeminiUnavailableError` is raised at once with the reset time. After the last attempt, `GeminiUnavailableError` is raised with a hint. Other errors propagate. `kg_extraction` passes its own policy (`--max-attempts`, `--retry-delay`). |
| Timeout | `ARCHGUARD_LLM_TIMEOUT` (600 s), set on the client as `HttpOptions(timeout)`. google-genai also sends it as the `X-Server-Timeout` deadline, so it must cover the longest generation even when streaming. |
| Token usage | `prompt_tokens`, `output_tokens`, `cached_tokens` and `total_tokens` from `usage_metadata`, summed per report |

## 6.6 Context caching

| Condition | Behaviour |
|---|---|
| `use_context_cache = true`, more than one batch, the same document for every batch (`llm_rubric`), and a rendered document of at least 8,000 characters | `caches.create` with the document and the system instruction, TTL 600 s; deleted after evaluation (best effort) |
| Smaller document, `single_call`, `hybrid`, or the cache API fails | The document is sent inline; Gemini's implicit prefix caching may still apply |

The sample documents are about 3,000 characters, so the explicit cache is not used for them.

## 6.7 Calls and cost profile per assessment

| Profile / usage | Scoring calls | Notes |
|---|---|---|
| `waf-pillar-v1`, default groups | 6 | One per pillar, run in parallel (`ARCHGUARD_LLM_CONCURRENCY`) |
| `waf-pillar-v1`, `--groups sec-5` | 1 | Smallest end-to-end test |
| `waf-pillar-v1`, with perspectives | 8 | Adds `sec-10` and `sec-11` |
| `waf-pillar-single-call-v1` | 1 | All pillars in one larger call |
| `waf-pillar-keyword-v1` | 0 | No LLM |
| `waf-checklist-v1` | 1 | All checklist items in one call |
| Synthesis enabled | +1 | Compact input (scores and recommendations only) |
| Follow-up questions (same process) | 0 scoring | Served from `ReportStore` |
| Harness turn | 0 Gemini calls by ArchGuard | The harness model's own calls are billed by the harness; ArchGuard calls Gemini only inside `score_document` (and `assess_group` for groups not yet scored). |

## 6.8 Harness integration (APM + MCP)

| Aspect | Implementation |
|---|---|
| Distribution | `apm install <repo> --target <harness>` deploys the skills, the `waf-assessor` agent and the prompts, and writes the `archguard-aga` server from `apm.yml` into the harness's MCP configuration. |
| Server | `.archguard/venv/bin/python -m archguard.mcp_server` (stdio JSON-RPC 2.0, protocol `2024-11-05`). `archguard.pth`, written by `setup_env.py`, makes the engine importable whichever skills folder the harness uses. |
| Instructions | `waf-assess/SKILL.md` (workflow, `score_document` once, presentation via `references/report-format.md`), `waf-assessor.agent.md` (persona, scope, refusal), prompts `/assess-architecture` and `/waf-improvements`. The harness decides when to load a skill from its `description`. |
| Tools | The seven `assessment_tools` functions; schemas in `mcp_server._TOOLS_METADATA`. |
| Document input | By path (`ingest_document(path=...)`, restricted to `ARCHGUARD_DOCUMENT_ROOT`, default the project root) so the HTML never passes through the harness model; pasted HTML is also accepted. |
| Errors | Any tool exception becomes an MCP result with `isError: true` and the message. The skill tells the model to explain it and, when Gemini is unavailable or a quota is exhausted, to ask the user to retry later instead of calling the tool again. |
| Checklist details | For checklist profiles `assess_group` returns `subgroups`, `evidenced` (with quotes) and `not_evidenced` instead of every criterion result, to keep the harness context small. |
| Topic scope | Enforced by the harness model from the instructions (scope and the exact refusal from `topic_guard` in `guardrails.json`). No pre-model classifier runs; `ScopeDecisionOut` and the `topic_guard` classifier settings remain for a harness that supports one. |
| Document policy | `ingest_document` rejects documents that are not Google Cloud architectures (`check_google_cloud_document`, no LLM), whatever the harness instructions say. |
| Fallback | Without MCP, `run_assessment.py` and `verify_evidence.py` run the same engine from the skill folder. |

## 6.9 Efficiency practices implemented

1. Structured JSON output only; no free-text parsing.
2. One call per pillar, run in parallel, with a concurrency cap. The batch mode can be configured.
3. Prompt order designed for caching (document first), plus an explicit cache for large documents.
4. Model tiering: pinned Flash for scoring; an optional Pro model only for synthesis, which receives a small input.
5. Content-addressed result caching: follow-ups and repeated questions trigger no scoring.
6. HTML is ingested by path outside the harness model; tools return compact summaries, with details on request (`include_details`, `assess_group`).
7. No LLM in the deterministic steps, including the Google Cloud document policy.
8. The conversation runs on the harness model; ArchGuard spends Gemini calls only on scoring.
9. Retries absorb transient overload, but a 429 that cannot recover (daily quota, or a reset later than the maximum retry delay) fails at once, so quota exhaustion does not cost minutes of silent waiting.

## 6.10 Latency observations (AI Studio, Free Tier)

| Measurement | Result |
|---|---|
| Streaming "Say hi", `gemini-flash-latest` (resolved to gemini-3.8-flash) | 71 s to the first token; Free Tier quota of 20 requests per day per model |
| Same request, `gemini-2.5-flash` | 0.97 s |
| Topic classifier with `gemini-3.1-flash-lite`, no thinking (former ADK agent) | 0.8–1.7 s per classification |
| `gemini-3.5-flash-lite` with `thinking_budget=0` | HTTP 400 (use `thinking_budget: null`) |
| `gemini-2.5-flash-lite` | HTTP 404 for new users |

These figures explain the pinned defaults (decision D13 in [01](01-system-architecture.md)). Model availability and quotas depend on the account and change over time, so treat the table as a snapshot.
