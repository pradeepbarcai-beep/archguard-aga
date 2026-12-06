# 02. Class Diagrams

All domain and configuration types are **frozen dataclasses** (immutable). Pydantic models exist only for the Gemini response schemas. Interfaces are `typing.Protocol`s; implementations satisfy them structurally, with no inheritance needed.

## 2.1 Document and assessment domain model

Modules: `ingestion/html_document.py`, `scoring/models.py`.

```mermaid
classDiagram
    direction LR

    class ParsedDocument {
        +str document_id
        +str title
        +str source
        +tuple~DocumentSection~ sections
        +str full_text
        +to_dict(include_text) dict
    }
    class DocumentSection {
        +str section_id
        +str title
        +int level
        +str text
    }
    ParsedDocument "1" *-- "1..*" DocumentSection

    class Criterion {
        +str criterion_id
        +str group_id
        +str kind
        +str title
        +str text
        +float weight = 1.0
        +tuple~str~ source_refs
        +dict metadata
        +str subgroup
    }

    class CriterionResult {
        +str criterion_id
        +str group_id
        +int level
        +int max_level
        +str rationale
        +tuple~Evidence~ evidence
        +tuple~str~ gaps
        +tuple~Recommendation~ recommendations
        +bool evidence_verified = True
        +str evaluator
        +str title
        +str subgroup
    }
    class Evidence {
        +str quote
        +str section_id
        +bool verified = False
    }
    class Recommendation {
        +str group_id
        +str criterion_id
        +str title
        +str detail
        +str priority = "medium"
        +float rank_score = 0.0
    }
    class EvaluationOutput {
        +tuple~CriterionResult~ results
        +str model
        +dict token_usage
    }
    class GroupScore {
        +str group_id
        +str name
        +str kind
        +float score
        +str level_label
        +float weight
        +int criteria_count
        +bool included_in_overall
    }
    class AssessmentReport {
        +str document_id
        +str title
        +str profile_id
        +str profile_hash
        +str graph_version
        +str evaluator
        +str model
        +float overall_score
        +tuple~GroupScore~ group_scores
        +tuple~CriterionResult~ criterion_results
        +tuple~Recommendation~ recommendations
        +str created_at
        +dict token_usage
        +str improvement_plan
        +to_dict() dict
    }

    CriterionResult "1" *-- "0..*" Evidence
    CriterionResult "1" *-- "0..*" Recommendation
    EvaluationOutput "1" *-- "0..*" CriterionResult
    AssessmentReport "1" *-- "1..*" GroupScore
    AssessmentReport "1" *-- "1..*" CriterionResult
    AssessmentReport "1" *-- "0..*" Recommendation
    CriterionResult ..> Criterion : criterion_id
    Evidence ..> DocumentSection : section_id
```

Notes:
- `Criterion.kind` is open-ended (`pillar`, `perspective`, and in future `principle`, `recommendation`, …).
- `PRIORITY_VALUES = {"high": 3, "medium": 2, "low": 1}` is used by the ranking (`scoring/models.py`).
- `AssessmentReport.model` is `None` for the keyword evaluator, and `improvement_plan` is `None` unless synthesis is enabled.

## 2.2 Scoring profile model

Module: `scoring/profile.py`. Built by `load_profile(path)` / `parse_profile(raw)`.

```mermaid
classDiagram
    direction LR
    class ScoringProfile {
        +str profile_id
        +str description
        +CriteriaConfig criteria
        +Rubric rubric
        +EvaluatorConfig evaluator
        +EvidencePolicy evidence_policy
        +AggregationConfig aggregation
        +RecommendationConfig recommendations
        +str profile_hash
        +str source_path
        +summary() dict
    }
    class CriteriaConfig {
        +str provider
        +tuple~GroupConfig~ groups
        +str query
        +dict options
        +group(group_id) GroupConfig
    }
    class GroupConfig {
        +str group_id
        +str name
        +str kind
        +float weight = 1.0
        +bool optional = False
        +tuple~str~ keywords
    }
    class Rubric {
        +tuple~RubricLevel~ levels
        +max_level int
        +label_for(level) str
    }
    class RubricLevel {
        +int value
        +str label
        +str description
    }
    class EvaluatorConfig {
        +str type
        +str batch = "per_group"
        +float temperature = 0.0
        +bool use_context_cache = True
        +str model
        +dict options
    }
    class EvidencePolicy {
        +bool require_verbatim_quote = True
        +int cap_level_without_evidence = 1
    }
    class AggregationConfig {
        +str criterion_to_group = "weighted_mean"
        +str group_to_overall = "weighted_mean"
        +float scale = 100
        +tuple~str~ include_kinds_in_overall = [pillar]
        +dict options
    }
    class RecommendationConfig {
        +int max_per_group = 3
        +int max_total = 10
        +str rank_by = "gap_x_weight"
        +bool synthesize_plan = False
    }
    ScoringProfile *-- CriteriaConfig
    ScoringProfile *-- Rubric
    ScoringProfile *-- EvaluatorConfig
    ScoringProfile *-- EvidencePolicy
    ScoringProfile *-- AggregationConfig
    ScoringProfile *-- RecommendationConfig
    CriteriaConfig "1" *-- "1..*" GroupConfig
    Rubric "1" *-- "2..*" RubricLevel
```

## 2.3 Strategy interfaces, implementations and registry

Modules: `graph/criteria.py`, `scoring/evaluators.py`, `scoring/aggregators.py`, `scoring/registry.py`.

```mermaid
classDiagram
    direction TB

    class CriteriaProvider {
        <<Protocol>>
        +load(profile, group_ids) list~Criterion~
    }
    class Neo4jCypherCriteriaProvider {
        -Driver _driver
        -bool _ready
        +load(profile, group_ids) list~Criterion~
        -_active_driver() Driver
    }
    class KuzuCriteriaProvider {
        -Path _db_path
        +load(profile, group_ids) list~Criterion~
    }
    class ProcessedJsonCriteriaProvider {
        +load(profile, group_ids) list~Criterion~
    }
    CriteriaProvider <|.. Neo4jCypherCriteriaProvider
    CriteriaProvider <|.. KuzuCriteriaProvider
    CriteriaProvider <|.. ProcessedJsonCriteriaProvider

    class Evaluator {
        <<Protocol>>
        +evaluate(document, criteria, profile) EvaluationOutput
    }
    class LlmRubricEvaluator {
        +name = "llm_rubric"
        -_generate
        -_cache
        -_delete_cache
        +evaluate(document, criteria, profile) EvaluationOutput
        #_shares_document() bool
        #_document_for_batch(document, batch, profile) str
    }
    class HybridEvaluator {
        +name = "hybrid"
        #_shares_document() bool = False
        #_document_for_batch(...) str  top-k relevant sections
    }
    class KeywordEvaluator {
        +name = "keyword"
        +evaluate(document, criteria, profile) EvaluationOutput
    }
    class GraphChecklistEvaluator {
        +name = "graph_checklist"
        -_generate
        +evaluate(document, criteria, profile) EvaluationOutput
    }
    Evaluator <|.. LlmRubricEvaluator
    Evaluator <|.. KeywordEvaluator
    Evaluator <|.. GraphChecklistEvaluator
    LlmRubricEvaluator <|-- HybridEvaluator

    class Aggregator {
        <<Protocol>>
        +combine(items, options) float
    }
    class WeightedMeanAggregator {
        +combine(items, options) float
    }
    class MinGateAggregator {
        +combine(items, options) float
    }
    Aggregator <|.. WeightedMeanAggregator
    Aggregator <|.. MinGateAggregator
    MinGateAggregator ..> WeightedMeanAggregator : uses

    class registry {
        <<module>>
        +CRITERIA_PROVIDERS dict
        +EVALUATORS dict
        +AGGREGATORS dict
        +register_criteria_provider(name)
        +register_evaluator(name)
        +register_aggregator(name)
        +create_criteria_provider(name)
        +create_evaluator(name)
        +create_aggregator(name)
    }
    registry ..> CriteriaProvider : creates
    registry ..> Evaluator : creates
    registry ..> Aggregator : creates

    class gemini_client {
        <<module>>
        +get_client() genai.Client  timeout = ARCHGUARD_LLM_TIMEOUT
        +generate_structured(contents, schema, model, temperature, system_instruction, cached_content, retry_policy, stream, thinking_budget, timeout_seconds)
        +generate_json(contents, model, temperature, system_instruction, max_output_tokens, retry_policy, stream)
        +parse_json_text(text) Any
        +default_retry_policy() RetryPolicy
        +cache_document(text, model, system_instruction, ttl_seconds) str
        +delete_cache(name)
        +merge_usage(*usages) dict
        -_call_with_retries(model, contents, config, policy, stream) _Result
        -_consume_stream(...) _Result
        -_quota_exhausted(error, hint, policy) bool
    }
    class RetryPolicy {
        +int max_attempts = 4
        +float base_delay_seconds = 2.0
        +float max_delay_seconds = 60.0
        +delay(attempt, hint) float
    }
    class GeminiUnavailableError {
        <<RuntimeError>>
    }
    gemini_client ..> RetryPolicy : uses
    gemini_client ..> GeminiUnavailableError : raises
    LlmRubricEvaluator ..> gemini_client : default callables
    GraphChecklistEvaluator ..> gemini_client : default callables
```

Registered names:

| Registry | Name | Class |
|---|---|---|
| `CRITERIA_PROVIDERS` | `neo4j_cypher` | `Neo4jCypherCriteriaProvider` (dynamically resolves to `KuzuCriteriaProvider` when `graph_backend=kuzu` or auto-fallback) |
| | `kuzu` | `KuzuCriteriaProvider` |
| | `processed_json` | `ProcessedJsonCriteriaProvider` |
| `EVALUATORS` | `llm_rubric` | `LlmRubricEvaluator` |
| | `hybrid` | `HybridEvaluator` |
| | `keyword` | `KeywordEvaluator` |
| | `graph_checklist` | `GraphChecklistEvaluator` |
| `AGGREGATORS` | `weighted_mean` | `WeightedMeanAggregator` |
| | `min_gate` | `MinGateAggregator` |

`LlmRubricEvaluator` accepts injectable `generate`, `cache` and `delete_cache` callables, which tests use. When they are not given, the `gemini_client` functions are looked up **at call time**, so patching the module also works.

`RetryPolicy` defaults are only the module fallback (`DEFAULT_RETRY_POLICY`, used when `kg_extraction.extract_section` is called without a policy). The `kg_extraction` command builds its own policy from `--max-attempts` (6) and `--retry-delay` (5 s, capped at 120 s). Scoring and synthesis calls use `default_retry_policy()`, built from `ARCHGUARD_LLM_MAX_ATTEMPTS` (6), `ARCHGUARD_LLM_RETRY_DELAY` (5 s) and `ARCHGUARD_LLM_MAX_RETRY_DELAY` (120 s). The topic guard passes its own policy (2 attempts, 1–2 s). `GeminiUnavailableError` is raised when retries are exhausted, or at once for a 429 that cannot recover by retrying (daily quota, or a reset later than `max_delay_seconds`).

## 2.4 Gemini response schemas (pydantic)

Module: `scoring/llm_schemas.py`.

```mermaid
classDiagram
    direction LR
    class BatchAssessmentOut {
        +list~CriterionAssessmentOut~ assessments
    }
    class CriterionAssessmentOut {
        +str criterion_id
        +int level
        +str rationale
        +list~EvidenceOut~ evidence
        +list~str~ gaps
        +list~RecommendationOut~ recommendations
    }
    class EvidenceOut {
        +str quote
        +str section_id
    }
    class RecommendationOut {
        +str title
        +str detail
        +Literal priority  high, medium or low
    }
    class ImprovementPlanOut {
        +str summary
        +list~str~ steps
    }
    class ChecklistOut {
        +list~ChecklistFindingOut~ findings
    }
    class ChecklistFindingOut {
        +str item_id
        +int level
        +str quote
        +str section_id
    }
    class ScopeDecisionOut {
        +bool in_scope
        +str reason
    }
    BatchAssessmentOut *-- CriterionAssessmentOut
    CriterionAssessmentOut *-- EvidenceOut
    CriterionAssessmentOut *-- RecommendationOut
    ChecklistOut *-- ChecklistFindingOut
```

`BatchAssessmentOut` is mapped to the frozen dataclasses (`CriterionResult`, `Evidence`, `Recommendation`) in `evaluators._to_result`, which also clamps the level to the rubric range. `ChecklistOut` (sparse: only addressed items) is mapped by `GraphChecklistEvaluator`; items without a finding get level 0. `ScopeDecisionOut` is the topic-guard classifier output (see 2.6).

## 2.5 Tool layer and stores

Modules: `tools/assessment_tools.py`, `tools/store.py`.

```mermaid
classDiagram
    direction LR
    class assessment_tools {
        <<module: public MCP-ready contract>>
        +ingest_document(html, path, source) dict
        +list_scoring_profiles() list~dict~
        +list_criteria_groups(profile_id) list~dict~
        +get_criteria(group_id, profile_id) dict
        +score_document(document_id, groups, profile_id, include_details) dict
        +assess_group(document_id, group_id, profile_id) dict
        +suggest_improvements(document_id, group_id, max_items, profile_id) list~dict~
        +configure(profile_directories, default_profile_path, document_store, report_store, providers, guardrails_path)
        +reset()
        +guardrail_policy() GuardrailPolicy
        +TOOL_FUNCTIONS tuple
        -_get_or_run_report(document_id, groups, profile_id) AssessmentReport
        -_provider_for(profile) CriteriaProvider
        -_resolve_profile(profile_id) ScoringProfile
        -_report_to_dict(report, include_details, scale) dict
        -_subgroup_summary(results, scale) list~dict~
    }
    class LruStore~T~ {
        -OrderedDict _items
        -int _max_items
        -Lock _lock
        +put(key, value)
        +get(key) V
        +items() list
        +clear()
    }
    class DocumentStore {
        max_items = 50
        +add(document)
        +require(document_id) ParsedDocument
    }
    class ReportStore {
        max_items = 200
        +find_with_group(document_id, profile_hash, graph_version, group_id) AssessmentReport
    }
    LruStore <|-- DocumentStore
    LruStore <|-- ReportStore
    assessment_tools --> DocumentStore : _documents
    assessment_tools --> ReportStore : _reports
    assessment_tools ..> engine : assess, load_criteria, resolve_group_ids
    assessment_tools ..> profile : load_profile
    assessment_tools ..> registry : create_criteria_provider
    assessment_tools ..> guardrails : load_guardrails, check_google_cloud_document
```

Module-level state in `assessment_tools`:
- `_documents` and `_reports`: the stores;
- `_providers`: one criteria provider instance per provider name;
- `_profile_cache`: path → (mtime, profile), so a profile is reloaded when its file changes;
- `_profile_directories` and `_default_profile_path`: overridable with `configure()`;
- `_guardrails_path` (overridable with `configure(guardrails_path=…)`) and `_guardrails_cache`: path → (mtime, policy), so `config/guardrails.json` is reloaded when it changes.

`ingest_document` applies `document_policy` after parsing and raises `ValueError(check.reason)` for a document that is not a Google Cloud architecture, so the document is never stored. For profiles whose criteria have a `subgroup` (checklist profiles), `score_document` adds `subgroups` (evidenced/total and score per principle) to each group instead of a joined `rationale`, and `assess_group` returns `subgroups`, `evidenced` and `not_evidenced` instead of `criterion_results`.

`ReportKey = (document_id, profile_hash, graph_version, tuple(group_ids))`. In code the generic base class is named `_LruStore` (private).

## 2.6 MCP server

Module: `mcp_server.py` (in `.apm/skills/waf-assess/scripts/archguard/`, like every module path in this document). It is a dependency-free stdio JSON-RPC 2.0 server; `scripts/mcp_server.py` is a launcher for running it without the `.archguard/venv` link.

```mermaid
classDiagram
    direction LR
    class mcp_server {
        <<module>>
        -_TOOLS_METADATA list  name, description, inputSchema per tool
        sets ARCHGUARD_SKIP_DOCKER_CHECK=1 by default
        +get_tools_module() module  lazy import of assessment_tools
        +handle_initialize(req_id, params) dict
        +handle_tools_list(req_id, params) dict
        +handle_tools_call(req_id, params) dict
        +process_message(line) dict
        +main()  reads stdin lines, writes one JSON response per line
    }
    mcp_server ..> assessment_tools : calls the tool function named in tools/call
```

- `initialize` reports protocol `2024-11-05`, `serverInfo.name = "archguard-aga"` and the `tools` capability; `tools/list` returns `_TOOLS_METADATA`; `ping` returns `{}`; notifications get no response.
- `tools/call` with an unknown tool returns JSON-RPC error `-32601`. Exceptions raised by a tool (`ValueError`, `GeminiUnavailableError`, Neo4j errors) become a result with `isError: true` and the message as text, so the harness model can explain them.
- `assessment_tools` is imported on the first tool call, so `initialize` and `tools/list` work before Neo4j or Gemini are configured; a missing setting becomes an `isError` result. Empty or unexpanded `${VAR}` values from the MCP configuration are treated as unset, so the workspace `.env` still applies.
- The tool list must match the public functions in `assessment_tools` (`TOOL_FUNCTIONS`); `tests/test_apm_artifact.py` checks the names.

## 2.7 Settings

Module: `config/settings.py`.

```mermaid
classDiagram
    direction LR
    class Settings {
        +str neo4j_uri
        +str neo4j_username
        +str neo4j_password  repr=False
        +str neo4j_database
        +bool skip_docker_check
        +str graph_backend = "auto"
        +Path kuzu_db_path
        +from_env(env_file) Settings
    }
    class LLMSettings {
        +bool use_vertexai
        +str api_key  repr=False
        +str project
        +str location
        +str model = "gemini-2.5-flash"
        +str synthesis_model
        +int max_attempts = 6
        +float retry_delay_seconds = 5.0
        +float max_retry_delay_seconds = 120.0
        +float timeout_seconds = 600.0
        +bool streaming = True
        +from_env(env_file) LLMSettings
    }
    class AssessmentSettings {
        +Path scoring_profile
        +Path document_root
        +int max_document_chars = 200000
        +int llm_concurrency = 4
        +Path guardrails = PACKAGE_DIR/config/guardrails.json
        +from_env(env_file) AssessmentSettings
    }
    class settings_module {
        <<module>>
        +settings : Settings  loaded at import
        +get_llm_settings() LLMSettings  lru_cache, lazy
        +get_assessment_settings() AssessmentSettings  lru_cache, lazy
        +PACKAGE_DIR Path  bundled resources
        +workspace_dir() Path  current working directory
        +workspace_path(value) Path
        +default_env_file() Path  ARCHGUARD_ENV_FILE or ./.env
    }
    settings_module --> Settings
    settings_module --> LLMSettings
    settings_module --> AssessmentSettings
```

Settings are read from the process environment first and then from the workspace `.env` file (`default_env_file()`). An empty process value or an unexpanded MCP reference such as `${NEO4J_PASSWORD}` counts as unset (`_process_value`), so the `.env` value still applies. `AssessmentSettings` resolves `document_root` (default `.`) against the working directory; `scoring_profile` and `guardrails` default to the files bundled in `PACKAGE_DIR/config/`, and a relative value is looked up in the working directory first and then in `PACKAGE_DIR`.

`LLMSettings.from_env` validates the retry and timeout values as positive numbers and requires `ARCHGUARD_LLM_MAX_RETRY_DELAY ≥ ARCHGUARD_LLM_RETRY_DELAY`.

## 2.8 Guardrail policy

Module: `guardrails.py`. Built by `load_guardrails(path)` / `parse_guardrails(raw)` from `config/guardrails.json` (bundled in the package).

```mermaid
classDiagram
    direction LR
    class GuardrailPolicy {
        +TopicGuardPolicy topic_guard
        +DocumentPolicy document_policy
    }
    class TopicGuardPolicy {
        +bool enabled
        +str scope
        +str refusal
        +str model = None
        +int thinking_budget = None
        +float timeout_seconds = 15.0
    }
    class DocumentPolicy {
        +bool require_google_cloud
        +int min_google_cloud_mentions
        +tuple~str~ google_cloud_markers
        +tuple~str~ other_cloud_markers
    }
    class CloudCheck {
        +tuple~str~ google_cloud_mentions
        +tuple~str~ other_cloud_mentions
        +bool accepted
        +str reason
    }
    class guardrails {
        <<module>>
        +load_guardrails(path) GuardrailPolicy
        +parse_guardrails(raw, context) GuardrailPolicy
        +check_google_cloud_document(document, policy) CloudCheck
    }
    GuardrailPolicy *-- TopicGuardPolicy
    GuardrailPolicy *-- DocumentPolicy
    guardrails ..> GuardrailPolicy : builds
    guardrails ..> CloudCheck : returns
    guardrails ..> ParsedDocument : checks
```

- `check_google_cloud_document` matches each distinct marker as a whole word on the normalised title and text (`evidence.normalize_for_match`). It accepts a document when at least `min_google_cloud_mentions` Google Cloud markers are found and they are at least as many as the other-cloud markers. `reason` lists what was detected.
- `TopicGuardPolicy.scope` and `refusal` are the source of the topic rules in the agent and skill instructions (`tests/test_apm_artifact.py` checks the refusal). `model`, `thinking_budget` and `timeout_seconds` configure an optional LLM topic classifier (`ScopeDecisionOut`) for a harness that supports a pre-model callback; no classifier runs in the current package. `TopicGuardPolicy.model = None` falls back to `ARCHGUARD_MODEL`, and `thinking_budget = None` keeps the model's default (Gemini 3.5 models reject `0`).
- Invalid values raise `ValueError` with the file path and key in the message.
