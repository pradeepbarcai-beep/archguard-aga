# 04. Data and Configuration

## 4.1 Knowledge graph model (Neo4j and embedded Kùzu content)

Loaded into Neo4j by `archguard/ingestion/neo4j_loader.py` (run through `.apm/skills/waf-knowledge-graph/scripts/load_graph.py`) or into embedded Kùzu (`.archguard/kuzu_db`) by `archguard/graph/kuzu_provider.py` from the section files `data/processed/gcp_well_architected_framework_<NN>_<section>.json` (schema `2.1-neo4j-graphrag`, written by `kg_extraction.py`). The 12 files (sections 0–11) merge into 1,083 nodes with 18 labels and 1,713 relationships, with no remaining placeholders. For Neo4j, load them with `load_graph.py --clean` (after confirmation); for Kùzu, the embedded database is populated automatically on first access.

```mermaid
erDiagram
    Framework ||--o{ Pillar : HAS_PILLAR
    Framework ||--o{ Perspective : HAS_PERSPECTIVE
    Pillar ||--o{ Principle : HAS_PRINCIPLE
    Pillar ||--o{ Section : HAS_SECTION
    Principle ||--o{ RecommendationGroup : HAS_RECOMMENDATION_GROUP
    RecommendationGroup ||--o{ Recommendation : HAS_RECOMMENDATION
    Recommendation }o--o{ GoogleCloudProduct : RECOMMENDS_PRODUCT
    Recommendation }o--o{ FocusArea : APPLIES_TO_FOCUS_AREA
    Section ||--o{ Table : CONTAINS_TABLE
    Table ||--o{ TableRow : HAS_ROW
    Section ||--o{ Diagram : ILLUSTRATED_BY
    KgNode {
        string id PK "sec-4.4.3.1, prod-cloud-monitoring, ..."
        string type "also the node label"
        string name
        string summary
        string full_text "structural nodes"
        string toc_number "structural nodes"
        string source_file
        bool placeholder "only until the owning file is loaded"
    }
```

Every node has the base label `KgNode` (unique `id`, constraint `archguard_kgnode_id_unique`) plus its type label. Other types: `CorePrinciple`, `PerspectivePillar`, `PerspectivePrinciple`, `AgentSkill`, `MetricOrFramework`, `Persona`. Other relationships: `EVALUATED_BY_SKILL`, `MAPS_TO_SKILL`, `DEFINES_FOCUS_AREA`, `DEPICTS`, `REFERENCES`. `TableRow.columns` is stored as the JSON string `columns_json`. The full-text index `archguard_kgnode_text` covers `name`, `summary`, `full_text`, `row_text` and `visual_description`.

| Group ID | Name | Kind (profile) | Weight (default profile) |
|---|---|---|---|
| `sec-4` | Operational excellence | pillar | 1.0 |
| `sec-5` | Security, privacy, and compliance | pillar | 1.5 |
| `sec-6` | Reliability | pillar | 1.5 |
| `sec-7` | Cost optimization | pillar | 1.0 |
| `sec-8` | Performance optimization | pillar | 1.0 |
| `sec-9` | Sustainability | pillar | 1.0 |
| `sec-10` | AI and ML perspective | perspective (optional) | 1.0 |
| `sec-11` | Financial services perspective | perspective (optional) | 1.0 |

**Enrichment.** `criteria.options.enrich_from_processed_json` can still append the `summary` and `key_statements` of a legacy processed JSON (`sections[]`) to `Criterion.text`. A relative path is resolved against the working directory. The default profile no longer uses it, because the summaries now live in the graph.

**Classification.** The graph labels pillars (`Pillar`) and perspectives (`Perspective`), but the profile's `criteria.groups` still decides which groups are scored and how they are weighted.

## 4.2 Criteria query contract

The profile's Cypher query receives the parameter `$group_ids` (a list of strings) and must return:

| Column | Required | Type | Default if absent |
|---|---|---|---|
| `criterion_id` | yes | string | |
| `group_id` | yes | string (must be a group defined in the profile) | |
| `title` | yes* | string | the group name |
| `text` | no | string | `""` (plus the enrichment) |
| `kind` | no | string | `GroupConfig.kind` |
| `weight` | no | number ≥ 0 | `1.0` |
| `source_refs` | no | list of strings | `()` |
| `related` | no | list of names | not added |
| `subgroup` | no | string (for example the principle name) | `""` |

\* A missing `title` falls back to the group name. A missing `criterion_id` or `group_id` raises `ValueError`.

Default query (`config/scoring/waf_pillar_v1.json`):

```cypher
MATCH (g:KgNode) WHERE g.id IN $group_ids
OPTIONAL MATCH (p:KgNode)
  WHERE (p:Principle OR p:PerspectivePrinciple) AND p.toc_number STARTS WITH g.toc_number + '.'
WITH g, p ORDER BY p.toc_number
WITH g, collect(p.name) AS principles
OPTIONAL MATCH (d:KgNode)-[:RECOMMENDS_PRODUCT]->(product:GoogleCloudProduct)
  WHERE d = g OR d.toc_number STARTS WITH g.toc_number + '.'
RETURN g.id AS criterion_id, g.id AS group_id, g.name AS title,
       coalesce(g.summary, '') + CASE WHEN size(principles) > 0
         THEN ' Principles: ' + reduce(joined = head(principles), name IN tail(principles) | joined + '; ' + name) + '.'
         ELSE '' END AS text,
       [g.id] AS source_refs, collect(DISTINCT product.name) AS related
```

Descendants are selected by `toc_number` prefix rather than by traversal, because `REFERENCES` and `HAS_PILLAR` edges lead into other pillars.

`config/scoring/waf_checklist_v1.json` returns one row per WAF recommendation instead: `criterion_id` is the recommendation ID, `group_id` the pillar, `subgroup` the principle name, `weight = 1 / items in the principle`, and `text` the summary plus `Products: …`. Principles are selected by ToC position (one level below a `Pillar`, two levels below a `Perspective`, excluding "Contributors"), and a principle without `Recommendation` nodes is itself the item. The six pillars give 176 rows, `sec-10` 85 and `sec-11` 39.

## 4.3 Scoring profile schema

Location: `archguard/config/scoring/*.json`, bundled with the engine in `.apm/skills/waf-assess/scripts/`. In this document, `config/...` paths are relative to the `archguard` package. Every `*.json` file in the directory of the default profile is discovered automatically.

| Key | Type | Default | Validation |
|---|---|---|---|
| `extends` | string (file name, relative) | | Deep merge: nested objects merge, other values replace. Circular chains are rejected. |
| `profile_id` | string | **required** | non-empty |
| `description` | string | `""` | |
| `criteria.provider` | string | **required** | must be registered (`neo4j_cypher`, `kuzu`, `processed_json`; `neo4j_cypher` dynamically resolves to Kùzu when `ARCHGUARD_GRAPH_BACKEND=kuzu` or on auto-fallback) |
| `criteria.query` | string | `null` | non-empty if present; required by `neo4j_cypher` |
| `criteria.options` | object | `{}` | e.g. `enrich_from_processed_json`, `processed_json` |
| `criteria.groups.<id>.name` | string | **required** | non-empty |
| `criteria.groups.<id>.kind` | string | **required** | non-empty |
| `criteria.groups.<id>.weight` | number | `1.0` | ≥ 0 |
| `criteria.groups.<id>.optional` | bool | `false` | optional groups are assessed only when requested |
| `criteria.groups.<id>.keywords` | string[] | `[]` | used by the `keyword` and `hybrid` evaluators |
| `rubric.levels[]` | `{value, label, description}` | **required** | at least 2 levels; `value` must equal the index (0, 1, 2, …) |
| `evaluator.type` | string | **required** | must be registered: `llm_rubric`, `hybrid`, `keyword`, `graph_checklist` |
| `evaluator.batch` | string | `per_group` | `per_group`, `per_criterion`, `single_call` |
| `evaluator.temperature` | number | `0.0` | between 0 and 2 |
| `evaluator.use_context_cache` | bool | `true` | |
| `evaluator.model` | string | `null` (falls back to `ARCHGUARD_MODEL`) | |
| `evaluator.options.top_k_sections` | int | `6` | `hybrid` only |
| `evaluator.options.level_thresholds` | number[] | evenly spaced | `keyword` only; length must equal the maximum level |
| `evidence_policy.require_verbatim_quote` | bool | `true` | |
| `evidence_policy.cap_level_without_evidence` | int | `1` | between 0 and the maximum level |
| `aggregation.criterion_to_group` | string | `weighted_mean` | must be registered |
| `aggregation.group_to_overall` | string | `weighted_mean` | must be registered |
| `aggregation.scale` | number | `100` | > 0 |
| `aggregation.include_kinds_in_overall` | string[] | `["pillar"]` | non-empty |
| `aggregation.options.gate_margin` | number | `40` | `min_gate` only, in score units |
| `recommendations.max_per_group` | int | `3` | ≥ 1 |
| `recommendations.max_total` | int | `10` | ≥ 1 |
| `recommendations.rank_by` | string | `gap_x_weight` | only `gap_x_weight` |
| `recommendations.synthesize_plan` | bool | `false` | also needs `ARCHGUARD_SYNTHESIS_MODEL` |

**`profile_hash`** = `sha256(canonical JSON of the merged profile)[:12]`. Any configuration change produces a new hash.

Shipped profiles:

| File | `profile_id` | Differences from the default |
|---|---|---|
| `waf_pillar_v1.json` | `waf-pillar-v1` (default) | `llm_rubric`, `per_group`, Neo4j criteria (pillar summary, principles, products) |
| `waf_pillar_keyword_v1.json` | `waf-pillar-keyword-v1` | `evaluator.type = keyword`, thresholds `[0.05, 0.2, 0.4, 0.6]` |
| `waf_pillar_single_call_v1.json` | `waf-pillar-single-call-v1` | `batch = single_call`, `use_context_cache = false` |
| `waf_checklist_v1.json` | `waf-checklist-v1` | `graph_checklist`, `single_call`, one criterion per WAF recommendation, rubric 0–3 (Not addressed, Mentioned, Partially implemented, Implemented), `cap_level_without_evidence = 0` |

## 4.4 Environment settings

Read from the process environment first (empty values and unexpanded `${VAR}` references count as unset), then from the workspace `.env` (`config/settings.py`). The workspace is the current working directory, which is the project root when a harness starts the MCP server; `ARCHGUARD_ENV_FILE` selects another file. The MCP configuration in `apm.yml` passes the Neo4j and Gemini variables as `${VAR}` references.

| Variable | Dataclass | Default | Required |
|---|---|---|---|
| `ARCHGUARD_GRAPH_BACKEND` | `Settings` | `auto` | no (`auto`, `neo4j`, `kuzu`) |
| `ARCHGUARD_KUZU_DB_PATH` | `Settings` | `.archguard/kuzu_db` | no |
| `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD`, `NEO4J_DATABASE` | `Settings` | | only if `ARCHGUARD_GRAPH_BACKEND=neo4j` |
| `ARCHGUARD_SKIP_DOCKER_CHECK` | `Settings` | `false` (the MCP server and `run_assessment.py` default it to `1`) | no |
| `GOOGLE_GENAI_USE_VERTEXAI` | `LLMSettings` | `false` | no |
| `GOOGLE_API_KEY` | `LLMSettings` | | if not using Vertex |
| `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION` | `LLMSettings` | | if using Vertex |
| `ARCHGUARD_MODEL` | `LLMSettings` | `gemini-2.5-flash` | no |
| `ARCHGUARD_SYNTHESIS_MODEL` | `LLMSettings` | unset | no |
| `ARCHGUARD_ENV_FILE` | all | `./.env` | no (process environment only) |
| `ARCHGUARD_COMPOSE_FILE` | `graph/container.py` | `./docker-compose.yml` | no |
| `ARCHGUARD_SCORING_PROFILE` | `AssessmentSettings` | bundled `config/scoring/waf_pillar_v1.json` | no |
| `ARCHGUARD_DOCUMENT_ROOT` | `AssessmentSettings` | `.` (working directory) | no |
| `ARCHGUARD_MAX_DOC_CHARS` | `AssessmentSettings` | `200000` | no (positive int) |
| `ARCHGUARD_LLM_CONCURRENCY` | `AssessmentSettings` | `4` | no (positive int) |
| `ARCHGUARD_GUARDRAILS` | `AssessmentSettings` | bundled `config/guardrails.json` | no |
| `ARCHGUARD_LLM_MAX_ATTEMPTS` | `LLMSettings` | `6` | no (positive int) |
| `ARCHGUARD_LLM_RETRY_DELAY` | `LLMSettings` | `5` (seconds) | no (positive number) |
| `ARCHGUARD_LLM_MAX_RETRY_DELAY` | `LLMSettings` | `120` (seconds) | no (positive number, ≥ the retry delay) |
| `ARCHGUARD_LLM_TIMEOUT` | `LLMSettings` | `600` (seconds) | no (positive number); also the server-side deadline |
| `ARCHGUARD_LLM_STREAMING` | `LLMSettings` | `true` | no (`1`/`true`/`yes` enable it) |

`LLMSettings` and `AssessmentSettings` are loaded lazily by `get_llm_settings()` and `get_assessment_settings()`, and cached with `lru_cache`. Relative paths are resolved against the working directory; for `ARCHGUARD_SCORING_PROFILE` and `ARCHGUARD_GUARDRAILS` a relative path that does not exist there is looked up in the package (`PACKAGE_DIR`), so `config/scoring/waf_checklist_v1.json` selects a bundled profile. The retry, timeout and streaming settings apply to scoring, plan synthesis and knowledge-graph extraction.

## 4.5 Guardrail policy (`config/guardrails.json`)

Loaded by `guardrails.load_guardrails` through `assessment_tools.guardrail_policy()`, and reloaded when the file's mtime changes. `document_policy` is enforced by `ingest_document`. `topic_guard.scope` and `refusal` are the source of the topic rules in `.apm/agents/waf-assessor.agent.md` and `waf-assess/references/guardrails.md`; update those files when changing them (`tests/test_apm_artifact.py` checks the refusal). The classifier keys (`enabled`, `model`, `thinking_budget`, `timeout_seconds`) are kept for a harness that supports a pre-model classifier; nothing reads them in the current package.

| Key | Type | Default (parser) | Shipped value | Validation |
|---|---|---|---|---|
| `topic_guard.enabled` | bool | `true` | `true` | |
| `topic_guard.model` | string or `null` | `null` (uses `ARCHGUARD_MODEL`) | `gemini-3.1-flash-lite` | non-empty if set |
| `topic_guard.thinking_budget` | int or `null` | `null` (model default) | `0` (no thinking) | ≥ 0. Gemini 3.5 models reject `0`, so use `null` with them. |
| `topic_guard.timeout_seconds` | number | `15` | `15` | > 0 |
| `topic_guard.scope` | string | **required** | software solution architecture topics | non-empty |
| `topic_guard.refusal` | string | **required** | fixed refusal sentence | non-empty |
| `document_policy.require_google_cloud` | bool | `true` | `true` | `false` disables the document check |
| `document_policy.min_google_cloud_mentions` | int | `2` | `2` | ≥ 1 |
| `document_policy.google_cloud_markers` | string[] | **required** | 32 product and platform names (`Google Cloud`, `GKE`, `Cloud Run`, `BigQuery`, …) | non-empty list of names |
| `document_policy.other_cloud_markers` | string[] | **required** | AWS, Azure, Oracle Cloud and Alibaba Cloud names | non-empty list of names |

Markers are matched as whole words on the normalised document title and text. A document is accepted when it names at least `min_google_cloud_mentions` distinct Google Cloud markers and at least as many as the other-cloud markers. `aws-serverless-order-processing.html` is rejected on purpose (`expected_alignment.json` marks it `rejected_by_document_policy`).

## 4.6 Report schema (output of `score_document`)

```jsonc
{
  "document_id": "c54277f971dabaa5",        // sha256(document text)[:16]
  "title": "Customer Analytics Data Pipeline on Google Cloud",
  "profile_id": "waf-pillar-v1",
  "profile_hash": "…12 hex…",
  "graph_version": "…12 hex…",              // sha256 over criterion id/title/text
  "evaluator": "llm_rubric",
  "model": "gemini-…",                       // null for keyword
  "overall_score": 46.4,
  "group_scores": [{
    "group_id": "sec-5", "name": "Security, privacy, and compliance", "kind": "pillar",
    "score": 25.0, "level_label": "Mentioned", "weight": 1.5, "criteria_count": 1,
    "included_in_overall": true,
    "rationale": "…", "gaps": ["…"], "evidence_count": 2
    // checklist profiles: "subgroups": [{"name": "…principle…", "evidenced": 3, "total": 7, "score": 28.6}]
    // instead of "rationale"
  }],
  "recommendations": [{
    "group_id": "sec-5", "criterion_id": "sec-5", "title": "…", "detail": "…",
    "priority": "high", "rank_score": 3.375
  }],
  "improvement_plan": null,
  "token_usage": {"prompt_tokens": 0, "output_tokens": 0, "cached_tokens": 0, "total_tokens": 0},
  "created_at": "2026-12-02T17:00:00+00:00",
  "criterion_results": [{                    // only with include_details=true (the CLI always sets it)
    "criterion_id": "sec-5", "group_id": "sec-5", "level": 1, "max_level": 4,
    "rationale": "…", "evidence": [{"quote": "…", "section_id": "access", "verified": true}],
    "gaps": ["…"], "evidence_verified": true, "evaluator": "llm_rubric"
  }]
}
```

Other tool outputs:
- `ingest_document` returns `{document_id, title, source, total_chars, sections[{section_id, title, level, chars}]}`.
- `ingest_document` raises `ValueError` with the policy reason when the document is not a Google Cloud architecture; nothing is stored.
- `assess_group` returns `{document_id, profile_id, graph_version, group, criterion_results, recommendations}`. For checklist profiles (criteria with a `subgroup`) it returns `subgroups`, `evidenced` (`criterion_id`, `title`, `subgroup`, `level`, `quote`, `section_id`) and `not_evidenced` (`criterion_id`, `title`, `subgroup`) instead of `criterion_results`.
- Through MCP, a failing tool returns a result with `isError: true` and the text `Error executing <tool>: <message>`.

## 4.7 Identity, versioning and cache keys

| Identifier | Derivation | Used for |
|---|---|---|
| `document_id` | `sha256(full_text)[:16]` | Store key. Re-ingesting the same content reuses cached results. |
| `profile_hash` | `sha256(merged profile JSON)[:12]` | Report traceability; part of the cache key |
| `graph_version` | `sha256(sorted criterion_id, title, text)[:12]` | Detects knowledge-graph changes; part of the cache key |
| Report cache key | `(document_id, profile_hash, graph_version, tuple(group_ids))` | `ReportStore` |
| Profile cache | `path → (mtime, ScoringProfile)` | Reloads a profile when its file changes |
| Guardrail cache | `path → (mtime, GuardrailPolicy)` | Reloads `config/guardrails.json` when it changes |

## 4.8 File locations

| Path | Content | Git |
|---|---|---|
| `.apm/skills/waf-assess/scripts/archguard/config/scoring/` | Scoring profiles (shipped) | tracked |
| `.apm/skills/waf-assess/scripts/archguard/config/guardrails.json` | Topic guard and Google Cloud document policy (shipped) | tracked |
| `.apm/skills/waf-knowledge-graph/references/` | ToC (`gcp_waf_toc.txt`) and extraction prompt (`kg-extraction-prompt.md`) for `kg_extraction` (shipped) | tracked |
| `data/processed/gcp_well_architected_framework_NN_*.json` | Section graph files (Neo4j source) | tracked |
| `tests/fixtures/graphs/test_graph.json` | Test graph fixture (offline `processed_json` provider in tests) | tracked |
| `data/input-documents/` | Repository sample documents (set `ARCHGUARD_DOCUMENT_ROOT=data/input-documents` to restrict paths to them); `samples/` holds 9 HTML samples (4 pillar-profile samples, including the AWS rejection case, and 5 `*-checklist-*` samples for `waf-checklist-v1`) and `expected_alignment.json` (expected levels per pillar, plus `checklist_profile` with expected overall ranges and observed scores) | tracked |
| `docker/neo4j/backups/neo4j.dump` | Dump of the full section graph; seeds an empty data volume on container start | tracked |
| `data/processed/.partial/` | `kg_extraction` saved parts for resuming | ignored |
| `data/reports/` | CLI reports `<stem>.<profile_id>.json` (`--out data/reports`; the CLI creates the folder) | ignored |
| `.archguard/` | Consumer runtime (`venv` with `archguard.pth`, and embedded `kuzu_db`), created by `setup_env.py` and `kuzu_provider.py` | ignored |
| `.agents/`, `.claude/`, `.mcp.json`, `apm_modules/`, ... | Output of `apm install` into this repository | ignored |
| `.env` | Secrets and settings | ignored |
