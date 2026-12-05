# ArchGuard-AI: WAF alignment assessment implementation plan

> **Historical document.** It describes the implementation before the APM refactoring: the code then lived in `src/archguard/` and `config/`, and the conversation ran in a Google ADK agent (`adk web`). The ADK agent has been removed; the engine now lives in `.apm/skills/waf-assess/scripts/archguard/` and is used through skills and an MCP server. See `README.md` and `docs/design/` for the current structure.

Add a configurable scoring pipeline that compares an HTML architecture document with the Google Cloud Well-Architected Framework knowledge graph and suggests improvements, exposed as MCP-ready local functions driven by an ADK agent (`adk web`) and fitted to the existing `config/`, `src/archguard/`, `data/` and `tests/` layout.

## 1. Scope

| In scope (this plan) | Out of scope (designed for, built later) |
|---|---|
| Parse an input HTML architecture document | MCP server wrapper |
| Read the WAF criteria from the Neo4j knowledge graph | Fine-tuning or re-extracting the knowledge graph |
| Configurable, swappable scoring (profile + strategies) | Custom web UI (React/Streamlit) |
| Score per pillar and overall (0–100), plus ranked improvement suggestions | Multi-agent (one agent per pillar) |
| Local Python functions with MCP-ready signatures | Persisting assessments in Neo4j |
| CLI entry point | Gemini Batch API for bulk runs |
| ADK agent that uses the local functions as tools, with `adk web` as the UI | |
| Unit tests and docs | |

## 2. Current codebase (baseline to align with)

```
ArchGuard-AI/
├── config/settings.py              # frozen @dataclass Settings.from_env(), own .env reader, module-level `settings`
├── data/
│   ├── architecture-documents/     # source HTML (WAF) + graph-old.json
│   └── processed/gcp_waf_graph.json# graph JSON loaded into Neo4j
├── docker/neo4j/ , docker-compose.yml , scripts/
├── ref-docs/                       # markdown reference docs + promts.txt
├── src/archguard/                  # namespace packages (no __init__.py)
│   ├── graph/client.py             # get_driver(), ensure_ready(), close_driver()
│   ├── graph/container.py          # Docker check
│   └── ingestion/neo4j_loader.py   # JSON -> Neo4j, argparse main(), run via `python -m src.archguard...`
└── tests/test_*.py                 # unittest + unittest.mock, imports `from src.archguard...`
```

Conventions the new code will follow:
- **Imports:** absolute imports for config (`from config.settings import ...`) and relative imports inside `src/archguard` (`from ..graph.client import get_driver`). Packages are namespace packages with no `__init__.py`; the only exception is the ADK agent package, which ADK requires to have one.
- **Models:** frozen `@dataclass` with a module docstring and an `__all__` at the bottom.
- **Validation:** `ValueError` with contextual messages, in the loader's style.
- **CLIs:** `main(argv: Optional[Sequence[str]] = None) -> int` with `argparse`, plus `if __name__ == "__main__": raise SystemExit(main())`. They are run with `.venv/bin/python -m src.archguard.<pkg>.<module>`.
- **Neo4j:** `get_driver()` plus `settings.neo4j_database`; tests inject a `MagicMock` driver as `test_neo4j_loader.py` does.
- **Tests:** `tests/test_<module>.py` using `unittest`.
- **Docs:** `README.md` sections plus markdown in `ref-docs/`.

Current knowledge graph (in Neo4j: 18 nodes):
- 12 `Section` nodes, `sec-1`…`sec-12`, which carry only `display_name`:
  - pillars: `sec-4` Operational excellence, `sec-5` Security, `sec-6` Reliability, `sec-7` Cost, `sec-8` Performance, `sec-9` Sustainability;
  - perspectives: `sec-10` AI/ML and `sec-11` Financial services.
- 6 `ConfigItem` skill nodes.
- The only relationship is `MENTIONS`.
- Section `summary` and `key_statements` exist only in `data/processed/gcp_waf_graph.json` → `sections[]`.

The graph **will be fine-tuned later**. Scoring must therefore not hard-code the graph shape, pillar IDs, rubric or weights.

## 3. Target folder structure (new items marked `+`)

```
ArchGuard-AI/
├── config/
│   ├── settings.py                       # ~ add LLMSettings + AssessmentSettings (lazy)
│   └── scoring/
│       └── + waf_pillar_v1.json          # default scoring profile (versioned)
├── data/
│   ├── architecture-documents/           # unchanged (WAF source)
│   ├── processed/                        # unchanged
│   ├── + input-documents/                # documents to assess (ARCHGUARD_DOCUMENT_ROOT default)
│   │   └── + samples/                    # CREATED: 4 sample docs + expected_alignment.json + README.md
│   └── + reports/.gitkeep                # optional JSON reports written by the CLI (gitignored content)
├── ref-docs/
│   └── + waf-assessment-implementation-plan.md   # this plan, committed for review
├── src/archguard/
│   ├── graph/
│   │   ├── client.py                     # unchanged
│   │   ├── container.py                  # unchanged
│   │   └── + criteria.py                 # CriteriaProvider protocol + Neo4jSectionCriteriaProvider
│   ├── ingestion/
│   │   ├── neo4j_loader.py               # unchanged
│   │   └── + html_document.py            # parse/load input HTML -> ParsedDocument
│   ├── + scoring/
│   │   ├── models.py                     # Criterion, CriterionResult, GroupScore, AssessmentReport, Recommendation
│   │   ├── profile.py                    # ScoringProfile dataclass + JSON loader/validator
│   │   ├── registry.py                   # name -> class registries (providers, evaluators, aggregators)
│   │   ├── gemini_client.py              # ONLY module calling google-genai (structured output, caching, retry)
│   │   ├── llm_schemas.py                # pydantic response schemas for Gemini structured output
│   │   ├── evaluators.py                 # LlmRubricEvaluator, KeywordEvaluator, HybridEvaluator
│   │   ├── evidence.py                   # verbatim-quote verification + evidence policy
│   │   ├── aggregators.py                # WeightedMeanAggregator, MinGateAggregator
│   │   ├── recommendations.py            # ranking/dedup of suggestions
│   │   ├── engine.py                     # assess(document, profile) orchestration
│   │   └── cli.py                        # `python -m src.archguard.scoring.cli <doc.html>`
│   ├── + tools/
│   │   ├── store.py                      # DocumentStore / ReportStore (in-memory, injectable)
│   │   └── assessment_tools.py           # MCP-ready public functions (the contract)
│   └── + agents/
│       └── waf_assessor/
│           ├── __init__.py               # `from . import agent` (ADK requirement)
│           └── agent.py                  # root_agent = LlmAgent(tools=[...local functions...])
└── tests/
    ├── + fixtures/test_profile.json      # tests reuse data/input-documents/samples/*.html
    ├── + test_html_document.py
    ├── + test_criteria.py
    ├── + test_scoring_profile.py
    ├── + test_evidence.py
    ├── + test_aggregators.py
    ├── + test_evaluators.py
    ├── + test_scoring_engine.py
    └── + test_assessment_tools.py
```

Why it is placed this way:
- `ingestion/` already means "bring documents into the system", so the input HTML parser goes there.
- `graph/` already owns Neo4j access, so the criteria queries go there.
- Scoring, the tool contract and the agent each get one new package, keeping concerns separate.
- `config/` keeps all configuration, including the scoring profiles.

## 4. Data flow

```
data/input-documents/x.html ──► ingestion.html_document.parse_html()
                                        │  ParsedDocument(document_id, title, sections[])
                                        ▼
config/scoring/waf_pillar_v1.json ─► scoring.profile.load_profile()
                                        │
           graph.criteria (provider named in profile) ─► Criterion[]  (Neo4j + processed JSON summaries)
                                        ▼
           scoring.evaluators (named in profile) ─► CriterionResult[]   (Gemini via gemini_client)
                                        ▼
           scoring.evidence (verify quotes, apply cap)  ─► adjusted CriterionResult[]
                                        ▼
           scoring.aggregators (named in profile) ─► GroupScore[] + overall
                                        ▼
           scoring.recommendations ─► ranked Recommendation[]
                                        ▼
                         AssessmentReport (cached by document_id + profile_hash + graph_version)
                                        ▼
        tools.assessment_tools (JSON dicts) ──► CLI  |  ADK agent (adk web)  |  (future) MCP server
```

## 5. Detailed design

### 5.1 Settings: `config/settings.py` (modify)
- Keep `Settings` and the module-level `settings` unchanged so existing imports and tests keep working.
- Add a frozen `@dataclass LLMSettings` with `from_env()`, reusing `_read_env_file`:
  - `GOOGLE_GENAI_USE_VERTEXAI` (bool via `_TRUE_VALUES`);
  - `GOOGLE_API_KEY` (required when Vertex is off; `field(repr=False)`);
  - `GOOGLE_CLOUD_PROJECT` and `GOOGLE_CLOUD_LOCATION` (required when Vertex is on);
  - `ARCHGUARD_MODEL` (default `gemini-flash-latest`) and `ARCHGUARD_SYNTHESIS_MODEL` (optional Pro model for the final improvement plan);
  - method `apply_to_environ()`: uses `os.environ.setdefault` for the `GOOGLE_*` variables, so ADK and google-genai pick them up from the project `.env`.
- Add a frozen `@dataclass AssessmentSettings`:
  - `ARCHGUARD_SCORING_PROFILE` (default `config/scoring/waf_pillar_v1.json`);
  - `ARCHGUARD_DOCUMENT_ROOT` (default `data/input-documents`);
  - `ARCHGUARD_MAX_DOC_CHARS` (default 200000);
  - `ARCHGUARD_LLM_CONCURRENCY` (default 4).
- Loading is **lazy**, through `get_llm_settings()` and `get_assessment_settings()` with `functools.lru_cache`. Importing Neo4j-only modules therefore never needs Gemini credentials.
- `.env.example`: add the new variables, commented, with placeholders.

### 5.2 Input document parsing: `src/archguard/ingestion/html_document.py` (new)
- `@dataclass(frozen=True) DocumentSection(section_id, title, level, text)`.
- `@dataclass(frozen=True) ParsedDocument(document_id, title, source, sections, full_text)` with `to_dict()`.
- `parse_html(html: str, source: Optional[str] = None) -> ParsedDocument`:
  - uses BeautifulSoup with the stdlib `html.parser` (no lxml needed);
  - drops `script`, `style`, `nav`, `header`, `footer` and `noscript`;
  - splits on `h1–h4`, using the heading `id` or a slug for the section id;
  - turns tables into `cell | cell` rows, and keeps `img[alt]` and `figcaption` text as diagram hints;
  - sets `document_id` = `sha256(normalised text)[:16]`;
  - raises `ValueError` when no text is extracted or the text exceeds `ARCHGUARD_MAX_DOC_CHARS`.
- `load_html(path: Path) -> str`: resolves the path and rejects anything outside `ARCHGUARD_DOCUMENT_ROOT` (path-traversal guard, needed for future MCP exposure).
- `main()` CLI: `python -m src.archguard.ingestion.html_document file.html` prints a section outline (debug aid, same pattern as `neo4j_loader`).

### 5.3 Criteria from the knowledge graph: `src/archguard/graph/criteria.py` (new)
- `Criterion` (defined in `scoring/models.py` and imported here): `criterion_id, kind, group_id, title, text, weight, source_refs, metadata`. `kind` is open-ended (`pillar | perspective | principle | recommendation | ...`).
- `class CriteriaProvider(Protocol)`: `load(config: Mapping) -> List[Criterion]` and `version(criteria) -> str` (a hash of the criterion IDs and texts, which becomes the `graph_version`).
- `Neo4jSectionCriteriaProvider(driver=None, processed_json_path=...)`:
  - runs the **Cypher taken from the profile** (default: `MATCH (s:Section) WHERE s.id IN $ids OPTIONAL MATCH (s)-[:MENTIONS]->(m) RETURN s, collect(m) AS mentions`) on `settings.neo4j_database`;
  - adds `summary` and `key_statements` from `data/processed/gcp_waf_graph.json` → `sections[]`, joined on `section_id`;
  - takes `kind` and `group_id` from the profile's `groups` mapping (e.g. `sec-5 → kind=pillar, group=security`);
  - uses the `get_driver()` / `ensure_ready()` lifecycle from `graph/client.py`.
- After graph fine-tuning, a new provider such as `Neo4jCypherCriteriaProvider` (purely config-driven: Cypher plus a field mapping) is registered and referenced from a new profile. The scoring code does not change.

### 5.4 Scoring profile: `config/scoring/waf_pillar_v1.json` + `scoring/profile.py`
Example profile:
```json
{
  "profile_id": "waf-pillar-v1",
  "description": "Pillar-level alignment against the current 18-node WAF graph",
  "criteria": {
    "provider": "neo4j_sections",
    "query": "MATCH (s:Section) WHERE s.id IN $ids OPTIONAL MATCH (s)-[:MENTIONS]->(m) RETURN s, collect(m) AS mentions",
    "groups": {
      "sec-4": {"name": "Operational excellence", "kind": "pillar"},
      "sec-5": {"name": "Security, privacy, and compliance", "kind": "pillar"},
      "sec-6": {"name": "Reliability", "kind": "pillar"},
      "sec-7": {"name": "Cost optimization", "kind": "pillar"},
      "sec-8": {"name": "Performance optimization", "kind": "pillar"},
      "sec-9": {"name": "Sustainability", "kind": "pillar"},
      "sec-10": {"name": "AI and ML", "kind": "perspective", "optional": true},
      "sec-11": {"name": "Financial services", "kind": "perspective", "optional": true}
    }
  },
  "rubric": {
    "levels": [
      {"value": 0, "label": "Not addressed", "description": "No mention of the concern."},
      {"value": 1, "label": "Mentioned", "description": "Named without design detail."},
      {"value": 2, "label": "Partially designed", "description": "Some mechanisms, notable gaps."},
      {"value": 3, "label": "Addressed", "description": "Concrete mechanisms and services specified."},
      {"value": 4, "label": "Exemplary", "description": "Measurable targets, validation, and ops processes."}
    ]
  },
  "evaluator": {"type": "llm_rubric", "batch": "per_group", "temperature": 0.0, "use_context_cache": true},
  "evidence_policy": {"require_verbatim_quote": true, "cap_level_without_evidence": 1},
  "aggregation": {
    "criterion_to_group": "weighted_mean",
    "group_to_overall": "weighted_mean",
    "group_weights": {},
    "scale": 100,
    "include_kinds_in_overall": ["pillar"]
  },
  "recommendations": {"max_per_group": 3, "max_total": 10, "rank_by": "gap_x_weight"}
}
```
- `scoring/profile.py`: frozen dataclasses (`ScoringProfile`, `RubricLevel`, `EvidencePolicy`, …) plus `load_profile(path) -> ScoringProfile`, which validates in the `neo4j_loader` style: known strategy names, rubric levels contiguous from 0, weights ≥ 0. Also computes a `profile_hash`.
- Any change to the rubric, weights, pillar set, evaluator or aggregator is a **config change**. New profiles can sit beside the old ones for A/B comparison.

### 5.5 Strategy registry: `scoring/registry.py`
- `CRITERIA_PROVIDERS = {"neo4j_sections": Neo4jSectionCriteriaProvider}`
- `EVALUATORS = {"llm_rubric": LlmRubricEvaluator, "keyword": KeywordEvaluator, "hybrid": HybridEvaluator}`
- `AGGREGATORS = {"weighted_mean": WeightedMeanAggregator, "min_gate": MinGateAggregator}`
- `register_evaluator(name)` (and the matching provider/aggregator functions): decorators for adding new strategies.

### 5.6 Evaluators: `scoring/evaluators.py`
All evaluators implement `evaluate(document, criteria, profile) -> List[CriterionResult]`.
- **`LlmRubricEvaluator`**: groups the criteria according to `evaluator.batch` (`per_criterion | per_group | single_call`). It makes one Gemini structured call per batch through `gemini_client`, runs batches concurrently up to `ARCHGUARD_LLM_CONCURRENCY`, and puts the rubric from the profile into the prompt. The prompt:
  1. sets the system role: "assess only against the supplied criteria";
  2. supplies the document (cached prefix);
  3. lists the criteria;
  4. asks for a level, a rationale, verbatim evidence quotes with section IDs, gaps, and recommendations that reference a criterion ID.
- **`KeywordEvaluator`**: deterministic, no LLM. Uses term overlap between the criterion text and keywords and the document sections, mapped onto the rubric. It is a baseline for tests, offline runs and sanity checks.
- **`HybridEvaluator`**: picks the top-k relevant sections per group by keyword score, then runs `LlmRubricEvaluator` on those sections only, to save tokens.

### 5.7 Gemini access: `scoring/gemini_client.py` + `scoring/llm_schemas.py`
- `get_client()`: `genai.Client(vertexai=…, project=…, location=…)` or `genai.Client(api_key=…)` from `LLMSettings`, cached.
- `generate_structured(contents, schema, *, model, temperature, cached_content=None) -> BaseModel`: uses `response_mime_type="application/json"` and `response_schema=schema`, with async (`client.aio`), retry with exponential backoff on 429/5xx, and token-usage logging.
- `cache_document(document, model, ttl)`: explicit context cache when the document is above the model's minimum cache size; otherwise it returns `None` and the caller falls back to inline content.
- `llm_schemas.py`: pydantic models `CriterionAssessmentOut` and `BatchAssessmentOut`. Pydantic is used only here, because google-genai's schema support needs it; the rest of the code uses dataclasses, matching the repo.

### 5.8 Evidence policy: `scoring/evidence.py`
- Normalises whitespace and case and checks that each quote is a substring of `document.full_text`. Unverified quotes are dropped.
- When `require_verbatim_quote` is set and no verified evidence remains, the level is capped at `cap_level_without_evidence`. The result is flagged `evidence_verified=False`.

### 5.9 Aggregation: `scoring/aggregators.py`
- Two levels: criterion → group, then group → overall. The groups included in the overall score are filtered by `include_kinds_in_overall`.
- `WeightedMeanAggregator`: `score = Σ(w·level/max_level)/Σw × scale`.
- `MinGateAggregator`: the weighted mean, capped at `(min group score + gate_margin)`, so one critical pillar with a very low score caps the overall score.
- With the current graph each group has one criterion, so level 1 is trivial. After fine-tuning it becomes recommendation coverage per pillar.

### 5.10 Recommendations: `scoring/recommendations.py`
- Collects the recommendations from the `CriterionResult`s, removes near-duplicates by normalised title, and ranks by `(max_level − level) × group_weight × priority`. Applies `max_per_group` and `max_total`.
- Optional synthesis: if `ARCHGUARD_SYNTHESIS_MODEL` is set, one extra call writes a prioritised improvement plan from the ranked list. This is the only place a Pro-tier model is used.

### 5.11 Engine: `scoring/engine.py`
- `assess(document: ParsedDocument, profile: ScoringProfile, *, provider=None, evaluator=None, aggregator=None) -> AssessmentReport`. Strategies can be injected for tests.
- `AssessmentReport` (dataclass, `to_dict()`): `document_id, title, profile_id, profile_hash, graph_version, model, overall_score, group_scores[], criterion_results[], recommendations[], created_at, token_usage`.

### 5.12 MCP-ready local functions: `src/archguard/tools/assessment_tools.py`
Design rules, so the functions can later become MCP tools without changes:
1. Module-level functions with full type hints and Google-style docstrings; these become the tool name, schema and description.
2. Parameters and return values are JSON-native only (`str`, `int`, `float`, `bool`, `list`, `dict`, `None`). Dataclasses are converted with `to_dict()`.
3. Handles instead of blobs: documents are ingested once and then referenced by `document_id`; reports are cached by `(document_id, profile_hash, graph_version)`.
4. No ADK or MCP imports. State lives in an injectable `tools/store.py` (`DocumentStore`, `ReportStore`), replaceable later by a persistent store.
5. Errors are `ValueError` with actionable messages, which map cleanly onto MCP tool errors and ADK tool errors.

| Function | Purpose |
|---|---|
| `ingest_document(html: Optional[str] = None, path: Optional[str] = None) -> dict` | Parse and store a document; returns `{document_id, title, sections:[{section_id,title,chars}]}` |
| `list_scoring_profiles() -> list[dict]` | Profiles found in `config/scoring/` |
| `list_criteria_groups(profile_id: Optional[str] = None) -> list[dict]` | Pillars and perspectives with kind and weight |
| `get_criteria(group_id: str, profile_id: Optional[str] = None) -> dict` | Criteria text and source refs for one group |
| `assess_group(document_id: str, group_id: str, profile_id: Optional[str] = None) -> dict` | Score a single pillar |
| `score_document(document_id: str, groups: Optional[list[str]] = None, profile_id: Optional[str] = None) -> dict` | Full report (cached) |
| `suggest_improvements(document_id: str, group_id: Optional[str] = None, max_items: int = 10, profile_id: Optional[str] = None) -> list[dict]` | Ranked suggestions taken from the cached report |

Future MCP conversion is a single new file `src/archguard/mcp/server.py` that registers each function with `@server.tool()`. No changes are needed in `tools/` or below.

### 5.13 CLI: `src/archguard/scoring/cli.py`
- `.venv/bin/python -m src.archguard.scoring.cli data/input-documents/x.html [--profile config/scoring/waf_pillar_v1.json] [--groups sec-5,sec-6] [--json] [--out data/reports/]`
- Calls `ensure_ready()` first, as `neo4j_loader.main` does. It uses `tools.assessment_tools`, so the CLI follows the same code path as the agent.

### 5.14 ADK agent: `src/archguard/agents/waf_assessor/`
- `__init__.py`: `from . import agent`.
- `agent.py`:
  - adds the project root (`Path(__file__).resolve().parents[4]`) to `sys.path` if it is missing. `adk web` only puts the agents directory on `sys.path`, but the `config.*` and `src.archguard.*` imports need the project root.
  - calls `get_llm_settings().apply_to_environ()`, so ADK's internal google-genai client uses the same AI Studio/Vertex config as the tools.
  - defines `root_agent = LlmAgent(name="waf_assessor", model=llm.model, description=..., instruction=..., tools=[ingest_document, ingest_uploaded_html, list_scoring_profiles, list_criteria_groups, get_criteria, assess_group, score_document, suggest_improvements])`. Plain functions are wrapped as `FunctionTool`s automatically.
  - `ingest_uploaded_html(tool_context: ToolContext) -> dict`: a thin ADK-only adapter in `agent.py`, not in `tools/`. It reads the HTML the user uploaded in `adk web` (user-content inline part or artifact), calls `ingest_document(html=...)`, and stores `document_id` in `tool_context.state["document_id"]`, so the HTML never goes back through the model.
- Agent instruction, summarised:
  1. get the document (upload, path, or pasted HTML);
  2. call `score_document` once;
  3. present the overall score and a per-pillar table with evidence;
  4. answer follow-ups with `get_criteria`, `assess_group` and `suggest_improvements` (served from the cache);
  5. never invent scores and always cite pillar IDs.
- Run it with `.venv/bin/adk web src/archguard/agents` from the project root, then open the ADK dev UI and select `waf_assessor`.
- Do **not** set `output_schema` on this agent, because it disables tool use.

## 6. Google model APIs (google-genai) vs ADK: efficient use

### 6.1 Roles
| Concern | google-genai (inside `scoring/`) | ADK (`agents/`) |
|---|---|---|
| Per-pillar or per-criterion scoring | Yes: one structured call per batch, deterministic config | No: an agent loop adds reasoning turns, tokens and variance |
| Aggregation, weights, evidence check | No LLM: plain Python | No LLM: plain Python |
| Conversation, drill-down, explanations | No | Yes: `LlmAgent` + function tools |
| File upload, session state, artifacts | No | Yes: `ToolContext.state` and the artifact service |
| UI and serving | No | `adk web` now, `adk api_server` (FastAPI) for a custom UI later |
| Agent behaviour testing | No | `adk eval` with eval sets |
| Future multi-agent | No | `ParallelAgent`/`SequentialAgent` around the same tools |
| Future MCP | Unchanged | `McpToolset` could point at the MCP server instead of local functions |

**Rule:** google-genai does the computation and ADK does the conversation and orchestration. The score must not depend on how the agent reasons, so the same document and profile give the same report through the CLI, the agent, or MCP later.

### 6.2 Efficiency recommendations
1. **Batching is configurable** (`evaluator.batch`). Today that is `per_group`: 6–8 calls, run in parallel. After graph fine-tuning, with many recommendations, keep `per_group` (one call scores all criteria of a pillar) instead of one call per recommendation. Use `single_call` for small documents to minimise latency.
2. **Context caching.** The document is the large, repeated part of every prompt. Put it first as a stable prefix and cache it once per assessment (`use_context_cache`). Below the minimum cache size, rely on Gemini's implicit prefix caching through the same prompt ordering.
3. **Hybrid pre-filtering.** Send each pillar only its top-k relevant sections. This cuts input tokens on long documents and becomes important once there are many fine-grained criteria.
4. **Model tiering.**
   - Flash for scoring and for the agent itself.
   - An optional Pro model only for the single synthesis call (`ARCHGUARD_SYNTHESIS_MODEL`).
   - All model choices are configurable.
5. **Structured output everywhere** (`response_schema`): no free-text parsing, fewer retries, and smaller outputs.
6. **Result caching** keyed by `(document_id, profile_hash, graph_version)`. Agent follow-ups (`suggest_improvements`, explanations) cost no extra scoring calls.
7. **Thin agent, small tool outputs.** Tools return summaries and IDs, and details come on demand. Do not return the full document or the full report repeatedly into the agent context.
8. **Concurrency cap and backoff** (`ARCHGUARD_LLM_CONCURRENCY`) to stay within rate limits; retry only on 429/5xx.
9. **Keep the LLM out of deterministic steps:** parsing, quote verification, aggregation, ranking and caching.
10. **Later:** Gemini Batch mode (about half the cost) for bulk or offline portfolio assessment, through the same `gemini_client` interface.

## 7. Implementation steps (ordered)
1. Copy this plan to `ref-docs/waf-assessment-implementation-plan.md`.
2. Add dependencies to `requirements.txt`: `google-genai`, `google-adk` and `beautifulsoup4`, with bounded ranges on releases published at least 7 days ago. Install them into `.venv` and check that ADK imports on Python 3.12.
3. `config/settings.py`: add `LLMSettings` and `AssessmentSettings` with lazy getters. Update `.env.example`, and add `data/reports/*` (keeping `.gitkeep`) to `.gitignore`.
4. `ingestion/html_document.py` + `tests/test_html_document.py` (using the sample documents).
5. `scoring/models.py`, `scoring/profile.py` and `config/scoring/waf_pillar_v1.json` + `tests/test_scoring_profile.py`.
6. `graph/criteria.py` + `tests/test_criteria.py` (mocked driver, real processed JSON).
7. `scoring/evidence.py` and `scoring/aggregators.py` + tests.
8. `scoring/gemini_client.py`, `scoring/llm_schemas.py`, `scoring/evaluators.py` and `scoring/registry.py` + `tests/test_evaluators.py` (Gemini mocked; the keyword evaluator is tested for real).
9. `scoring/recommendations.py` and `scoring/engine.py` + `tests/test_scoring_engine.py`.
10. `tools/store.py` and `tools/assessment_tools.py` + `tests/test_assessment_tools.py`.
11. `scoring/cli.py`.
12. `agents/waf_assessor/` (ADK agent + upload adapter).
13. README: an "Assessing an architecture document" section (CLI, `adk web`, profiles, adding a strategy, and the future MCP note). Add the verification commands to `AGENTS.md`.

## 8. Files to modify / create
| File | Change |
|---|---|
| `requirements.txt` | add `google-genai`, `google-adk`, `beautifulsoup4` |
| `.env.example` | add LLM and assessment variables |
| `.gitignore` | ignore `data/reports/*` except `.gitkeep` |
| `config/settings.py` | add `LLMSettings`, `AssessmentSettings` and lazy getters (existing `Settings` untouched) |
| `config/scoring/waf_pillar_v1.json` | new default scoring profile |
| `data/input-documents/samples/*` | **done**: sample documents, `expected_alignment.json`, README |
| `data/reports/.gitkeep` | new folder |
| `src/archguard/ingestion/html_document.py` | new |
| `src/archguard/graph/criteria.py` | new |
| `src/archguard/scoring/*.py` (11 modules) | new |
| `src/archguard/tools/{store,assessment_tools}.py` | new |
| `src/archguard/agents/waf_assessor/{__init__,agent}.py` | new |
| `tests/fixtures/test_profile.json`, `tests/test_*.py` (8 files) | new |
| `README.md`, `AGENTS.md`, `ref-docs/waf-assessment-implementation-plan.md` | docs |

## 9. Verification
- [ ] Existing tests still pass: `.venv/bin/python -m unittest discover -s tests`.
- [ ] New unit tests, with Gemini and the Neo4j driver mocked:
  - HTML sectioning, tables and alt text; size limit; path-traversal rejection;
  - profile validation errors; the `profile_hash` is stable;
  - the criteria provider joins Neo4j rows with the JSON summaries;
  - evidence verification and level capping;
  - `weighted_mean` and `min_gate` maths;
  - changing only the profile JSON changes weights and scores, with no code change;
  - `KeywordEvaluator` runs end to end without any LLM;
  - every public function in `assessment_tools` has type hints and a docstring, and its output survives `json.dumps` (MCP-readiness check).
- [ ] End to end (Neo4j via `docker compose up -d --wait`, real Gemini), on every file in `data/input-documents/samples/`:
  - `python -m src.archguard.scoring.cli data/input-documents/samples/gcp-retail-platform-waf-aligned.html`;
  - each overall score and pillar level falls within the ranges in `samples/expected_alignment.json`, and the expected gaps appear in the recommendations;
  - the AWS document is reported as targeting another cloud;
  - a re-run hits the cache;
  - the report shows `profile_id`, `graph_version` and the model.
- [ ] Agent: run `.venv/bin/adk web src/archguard/agents`, then:
  - upload an HTML document;
  - ask "How well does this align with WAF?";
  - drill into Security;
  - ask for an improvement plan, and confirm no re-scoring calls are made.

## 10. Risks / considerations
- **The thin current graph** (pillar level only) means coarse scores and recommendations that lean on Gemini's general WAF knowledge. The generic `Criterion` model and the profile-driven provider make the planned fine-tuning a data and config change.
- **LLM variance.** Mitigations: the rubric, temperature 0, evidence verification, deterministic aggregation, caching, and versioned profile, graph and model in every report.
- **Data handling.** Documents are sent to Gemini, with Vertex AI as the enterprise option. File paths are restricted to `ARCHGUARD_DOCUMENT_ROOT`.
- **ADK specifics** need checking against the installed version: how `adk web` delivers uploads (inline part vs artifact) and the `sys.path` setup. The fallbacks are a path or pasted HTML.
- **Dependency churn** (ADK, google-genai): versions are pinned, and all ADK code is isolated in `agents/` and all Gemini code in `scoring/gemini_client.py`.
- **Import-time validation in `config/settings.py`.** The new settings load lazily, so Neo4j-only commands and existing tests are unaffected.

## 11. Implementation notes (deviations from the plan)
- **Criteria providers** are named `neo4j_cypher` (Cypher from the profile, optional enrichment from the processed JSON) and `processed_json` (offline, no Neo4j), instead of `neo4j_sections`.
- **Group weights and keywords** live on each group in `criteria.groups`, not in a separate `aggregation.group_weights` map.
- **Profile inheritance:** profiles support `"extends"`. `config/scoring/waf_pillar_keyword_v1.json` is an offline profile that inherits the default and uses the `keyword` evaluator.
- **ADK uploads** are handled by a `before_model_callback` (`ingest_uploaded_documents`), not an `ingest_uploaded_html` tool. The HTML is ingested and replaced by a note with its `document_id` before the model sees it.
- **Agent instruction:** the agent uses `static_instruction`, which is cache friendly and not templated.
- **Agent tool errors:** tools are wrapped so a `ValueError` returns `{"status": "error", ...}` instead of failing the run.
- **Concurrency:** Gemini calls run in parallel in a thread pool rather than with asyncio, so tools also work when ADK calls them from its event loop.
- **Pinned versions:** `google-adk==2.15.0`, `google-genai==2.34.0` (ADK requires `<3`), `beautifulsoup4==4.15.0`.
