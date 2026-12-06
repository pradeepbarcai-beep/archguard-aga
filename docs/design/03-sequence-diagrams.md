# 03. Sequence Diagrams

## 3.1 CLI: score a document (cache miss)

`python -m archguard.scoring.cli <file.html> [--profile ID] [--groups ...] [--out DIR]`

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant CLI as scoring/cli.main
    participant T as tools.assessment_tools
    participant P as ingestion.html_document
    participant GR as guardrails
    participant DS as DocumentStore
    participant PR as profile.load_profile
    participant E as scoring.engine
    participant CP as CriteriaProvider
    participant RS as ReportStore
    participant EV as Evaluator
    participant EP as evidence
    participant AG as Aggregator
    participant RC as recommendations

    User->>CLI: file path + options
    CLI->>CLI: read file (any local path)
    CLI->>T: ingest_document(html, source)
    T->>P: parse_html(html, source)
    P-->>T: ParsedDocument (document_id = sha256(text)[:16])
    T->>T: guardrail_policy() (bundled config/guardrails.json, cached by file mtime)
    opt document_policy.require_google_cloud (default)
        T->>GR: check_google_cloud_document(document, document_policy)
        GR-->>T: CloudCheck(google_cloud_mentions, other_cloud_mentions, accepted, reason)
        alt not accepted (fewer than 2 Google Cloud services, or outnumbered by other-cloud terms)
            T-->>CLI: ValueError(reason) → "Assessment failed: Only Google Cloud architectures …", exit 1
        end
    end
    T->>DS: add(document)
    T-->>CLI: {document_id, title, sections}
    CLI->>T: score_document(document_id, groups, profile_id, include_details=True)
    T->>DS: require(document_id)
    T->>PR: _resolve_profile(profile_id) (cached by file mtime)
    T->>E: resolve_group_ids(profile, groups)
    T->>E: load_criteria(profile, group_ids, provider)
    E->>CP: load(profile, group_ids)
    CP-->>E: Criterion[]
    T->>T: key = (doc_id, profile_hash, criteria_version, groups)
    T->>RS: get(key)
    RS-->>T: miss
    T->>E: assess(document, profile, criteria=...)
    E->>EV: evaluate(document, criteria, profile)
    EV-->>E: EvaluationOutput
    loop each CriterionResult
        E->>EP: apply_evidence_policy(document, result, policy)
    end
    E->>AG: combine() per group (criterion_to_group)
    E->>AG: combine() overall (group_to_overall)
    E->>RC: rank_recommendations(results, profile)
    opt synthesize_plan and ARCHGUARD_SYNTHESIS_MODEL set
        E->>RC: synthesize_improvement_plan(...) (1 Gemini call)
    end
    E-->>T: AssessmentReport
    T->>RS: put(key, report)
    T-->>CLI: report dict (compact + criterion_results)
    opt --out DIR
        CLI->>CLI: write DIR/<stem>.<profile_id>.json
    end
    CLI-->>User: text summary or JSON (--json)
```

## 3.2 Criteria loading (Neo4j and embedded Kùzu)

`Neo4jCypherCriteriaProvider.load` and `KuzuCriteriaProvider.load` (`graph/criteria.py`, `graph/kuzu_provider.py`).

```mermaid
sequenceDiagram
    autonumber
    participant REG as registry.create_criteria_provider
    participant CP as Neo4jCypherCriteriaProvider
    participant KP as KuzuCriteriaProvider
    participant GC as graph.client
    participant N as Neo4j (Docker / Remote)
    participant KZ as Embedded Kùzu (.archguard/kuzu_db)
    participant J as processed JSON file

    REG->>REG: check settings.graph_backend (auto | neo4j | kuzu)
    alt backend is neo4j or (auto and is_neo4j_reachable())
        REG-->>CP: create Neo4jCypherCriteriaProvider
        alt first use of this provider instance
            CP->>GC: ensure_ready()
            GC->>N: verify_connection()
        end
        CP->>GC: get_driver()
        CP->>N: session(database).execute_read(run(query, group_ids))
        N-->>CP: rows {criterion_id, group_id, title, text?, source_refs?, related?}
    else backend is kuzu or (auto fallback)
        REG-->>KP: create KuzuCriteriaProvider
        KP->>KZ: ensure_kuzu_database() (populates from data/processed/*.json on first run)
        KP->>KZ: load_kuzu_checklist_rows / load_kuzu_pillar_rows
        KZ-->>KP: rows {criterion_id, group_id, title, text?, source_refs?, related?}
    end
    opt options.enrich_from_processed_json is set
        CP->>J: _load_enrichment(options.enrich_from_processed_json)
        J-->>CP: section_id → {title, summary, statements}
    end
    loop each row
        Note over CP,KP: _row_to_criterion maps row to Criterion record
    end
```

## 3.3 Gemini evaluation (`LlmRubricEvaluator.evaluate`)

```mermaid
sequenceDiagram
    autonumber
    participant EV as LlmRubricEvaluator
    participant GCL as gemini_client
    participant TP as ThreadPoolExecutor
    participant G as Gemini API

    EV->>EV: model = evaluator.model or LLMSettings.model
    EV->>EV: system_instruction = role + rules + rubric
    EV->>EV: batches = batch_criteria(criteria, evaluator.batch)
    opt use_context_cache and batches > 1 and same document for all batches
        EV->>GCL: cache_document(rendered document, model, system_instruction)
        alt document >= 8,000 chars and the API accepts it
            GCL->>G: caches.create(ttl=600s)
            G-->>GCL: cache name
        else
            GCL-->>EV: None (send the document inline)
        end
    end
    EV->>TP: map(run, batches) with workers = min(ARCHGUARD_LLM_CONCURRENCY, batches)
    par one call per batch
        TP->>GCL: generate_structured([document?, criteria prompt], BatchAssessmentOut, model, temperature, system_instruction, cached_content)
        loop attempt 1..ARCHGUARD_LLM_MAX_ATTEMPTS (default 6)
            alt ARCHGUARD_LLM_STREAMING (default)
                GCL->>G: models.generate_content_stream(response_mime_type=application/json, response_schema)
                G-->>GCL: text chunks, the last carries usage_metadata and finish_reason
            else streaming off
                GCL->>G: models.generate_content(...)
            end
            alt HTTP 429 with a daily quota (quotaId …PerDay…) or RetryInfo > max retry delay
                GCL-->>TP: raise GeminiUnavailableError("quota is exhausted … resets in about N minute(s)") (no retry)
            else HTTP 408/429/5xx or network/timeout error (also mid-stream) and attempts left
                GCL->>GCL: log a warning, discard partial text, sleep 5s, 10s, 20s … (max 120s, server RetryInfo is a floor)
            else attempts exhausted
                GCL-->>TP: raise GeminiUnavailableError("unavailable after N attempt(s) …")
            end
        end
        GCL->>GCL: parse the joined text with the schema
        GCL-->>TP: (BatchAssessmentOut, token usage)
    end
    opt cache created
        EV->>GCL: delete_cache(name) (in finally)
    end
    EV->>EV: map by criterion_id. Missing → level 0, evidence_verified = False
    EV->>EV: clamp level to 0..max_level
    EV-->>EV: EvaluationOutput(results, model, summed usage)
```

`HybridEvaluator` follows the same flow, but `_shares_document()` is `False` (so no shared cache), and each batch's document part contains only the top-k relevant sections.

### 3.3.1 Graph checklist evaluation (`GraphChecklistEvaluator.evaluate`, `waf-checklist-v1`)

```mermaid
sequenceDiagram
    autonumber
    participant EV as GraphChecklistEvaluator
    participant GCL as gemini_client
    participant G as Gemini API
    participant EN as engine

    EV->>EV: system_instruction = build_checklist_instruction(profile) (static)
    EV->>EV: batches = batch_criteria(criteria, "single_call") → 1 batch
    EV->>GCL: generate_structured([document, checklist grouped by pillar and principle], ChecklistOut)
    GCL->>G: models.generate_content_stream(response_schema = ChecklistOut) (same retry loop as 3.3)
    G-->>GCL: streamed JSON with sparse findings {item_id, level, quote, section_id}
    GCL-->>EV: (ChecklistOut, token usage)
    loop each checklist item (criterion)
        EV->>EV: finding? level (clamped) + quote : level 0
        EV->>EV: template rationale and gap, graph item as recommendation when level < max
    end
    EV-->>EN: EvaluationOutput
    EN->>EN: apply_evidence_policy (unverified quote → level 0)
    EN->>EN: weighted_mean per pillar (weight = 1 / items in principle), overall, ranking
```

## 3.4 Follow-up calls served from the cache

`assess_group` and `suggest_improvements` after `score_document` (no LLM calls).

```mermaid
sequenceDiagram
    autonumber
    participant C as Client (MCP server or CLI)
    participant T as assessment_tools
    participant RS as ReportStore
    participant E as engine

    C->>T: assess_group(document_id, "sec-5")
    T->>T: profile.criteria.group("sec-5") (validate)
    T->>RS: find_with_group(document_id, profile_hash, None, "sec-5")
    alt a cached report contains sec-5
        RS-->>T: report
    else no cached report (e.g. optional perspective sec-10)
        T->>E: _get_or_run_report(document_id, ["sec-5"])
        Note over E: runs the 3.1 flow for one group (1 Gemini call)
    end
    alt criteria have a subgroup (checklist profile)
        T-->>C: {group, subgroups[evidenced/total, score], evidenced[quote, section_id], not_evidenced, recommendations}
    else
        T-->>C: {group, criterion_results, recommendations}
    end

    C->>T: suggest_improvements(document_id, group_id=None, max_items=10)
    T->>T: _get_or_run_report(document_id, None, profile_id)
    T->>RS: get(key) → hit
    T-->>C: ranked recommendations[:max_items]
```

`_get_or_run_report` always reloads the criteria first, which is cheap and needs no LLM. A changed graph therefore produces a new `graph_version` and a cache miss.

## 3.5 Harness: assess a document through MCP

The harness (Claude Code, Copilot, Cursor, Codex, OpenCode, Windsurf, Devin, ...) loads the `waf-assessor` agent or the `waf-assess` skill and calls the `archguard-aga` MCP server, which it started with `.archguard/venv/bin/python -m archguard.mcp_server` in the project root.

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant H as Harness (model + waf-assess skill / waf-assessor agent)
    participant S as archguard.mcp_server (stdio)
    participant T as assessment_tools

    H->>S: initialize, tools/list (on start)
    S-->>H: serverInfo archguard-aga, 7 tool schemas
    U->>H: "/assess-architecture docs/payments.html" or "Assess docs/payments.html"
    Note over H: topic scope and refusal come from the agent/skill instructions<br/>(topic_guard in guardrails.json); off-topic requests are refused by the harness model
    H->>S: tools/call ingest_document {path: "docs/payments.html"}
    S->>T: ingest_document(path=...)
    Note over T: path resolved against ARCHGUARD_DOCUMENT_ROOT (default: working directory = project root);<br/>outside the root → ValueError
    alt Google Cloud document
        T-->>S: {document_id, title, sections}
        S-->>H: result content (JSON text), isError=false
    else rejected by the document policy (or empty / oversized)
        T-->>S: ValueError(reason)
        S-->>H: result "Error executing ingest_document: reason", isError=true
        H-->>U: explains the Google Cloud policy
    end
    H->>S: tools/call score_document {document_id, profile_id: "waf-checklist-v1"}
    S->>T: score_document(...) (3.1 flow; 1 Gemini call for the checklist profile)
    T-->>S: compact report dict
    S-->>H: result content (JSON text)
    H-->>U: overall score, pillar table, top recommendations (report-format.md)

    U->>H: "Explain the security score"
    H->>S: tools/call assess_group {document_id, group_id: "sec-5"}
    S->>T: assess_group(...) → served from ReportStore (3.4)
    S-->>H: principles, evidenced items with quotes, gaps
    H-->>U: explanation with evidence
```

- The skill tells the model to call `score_document` once per document; follow-ups reuse the cached report in the server process.
- The HTML never passes through the harness model when a path is used; only the compact JSON results do.
- Without the MCP server, the skill falls back to `scripts/run_assessment.py`, which runs the same `ingest_document` → `score_document` calls in its own process and prints Markdown or JSON (exit code 1 with `Assessment failed: …` on errors).

## 3.6 Error paths

```mermaid
sequenceDiagram
    autonumber
    participant C as Caller
    participant T as assessment_tools
    participant X as Lower layers

    C->>T: tool call
    T->>X: ...
    alt ValueError (unknown document_id / group / profile, path outside root,<br/>empty or oversized document, not a Google Cloud document,<br/>invalid profile or guardrail policy, schema-invalid or empty Gemini response)
        X-->>T: raise ValueError
    else Gemini unavailable (retries exhausted, or quota exhausted)
        X-->>T: raise GeminiUnavailableError (a RuntimeError)
    else Graph backend unavailable (Neo4j down when backend=neo4j, or Kùzu missing)
        X-->>T: raise RuntimeError (ensure_ready), Neo4jError / DriverError, or ImportError
    end
    alt caller is the CLI
        T-->>C: "Assessment failed: ..." on stderr, exit code 1
    else caller is the MCP server (handle_tools_call)
        T-->>C: result {content: "Error executing <tool>: ...", isError: true}<br/>(any exception; the skill tells the model to explain it and, for an unavailable model, to retry later)
    end
    Note over X: Gemini non-retryable APIError (for example 400 or 404 for an unknown model): propagates.<br/>The CLI does not wrap it (traceback); the MCP server reports it as an isError result.
```
