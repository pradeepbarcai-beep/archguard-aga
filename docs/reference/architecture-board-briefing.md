# ArchGuard-AI: Architecture Review Board Briefing

> **Historical document.** It describes the implementation before the APM refactoring: the code then lived in `src/archguard/` and `config/`, and the conversation ran in a Google ADK agent (`adk web`). The ADK agent has been removed; the engine now lives in `.apm/skills/waf-assess/scripts/archguard/` and is used through skills and an MCP server. See `README.md` and `docs/design/` for the current structure.

A briefing for presenting the WAF alignment assessment implementation to the Architecture Review Board, written as a sequence of slides, each with what to say.

---

## 1. What ArchGuard-AI does

**The problem:** Architecture reviews against the Google Cloud Well-Architected Framework (WAF) are manual, slow, and depend on who reviews. AI-generated designs are making the volume grow.

**What it does:** ArchGuard-AI reads an architecture document (HTML) and compares it with a knowledge graph built from the Google WAF. It returns:
- an **overall alignment score (0–100)**;
- a **score per pillar**: Operational excellence, Security, Reliability, Cost, Performance and Sustainability;
- **evidence**: quotes from the document that justify each score;
- **ranked improvement recommendations**.

**How you use it:** from a command line, through a conversational agent with a web UI, or as functions that can later be published as MCP services.

---

## 2. Architecture at a glance

```
            ┌──────────────────────────────────────────────┐
 User  ───► │  ADK Agent (web UI)   │   CLI                 │  ← how people use it
            └──────────────┬───────────────────────────────┘
                           ▼
            ┌──────────────────────────────────────────────┐
            │  Tool functions (MCP-ready contract)          │  ← one entry point for all clients
            └──────────────┬───────────────────────────────┘
                           ▼
 ┌───────────┐   ┌──────────────────────┐   ┌──────────────────────────┐
 │ Document  │   │ Scoring engine       │   │ Knowledge graph (Neo4j)   │
 │ parser    │──►│ evaluate → verify →  │◄──│ WAF pillars & criteria    │
 │ (HTML)    │   │ aggregate → rank     │   └──────────────────────────┘
 └───────────┘   └─────────┬────────────┘
                           ▼
                 Gemini (AI Studio or Vertex AI)
                 + Scoring profiles (JSON config)
```

**Key message:** each layer has one job. The agent never computes scores; it calls the same functions the CLI uses.

---

## 3. What happens when a document is assessed

1. **Parse.** The HTML is split into sections. Tables become text rows, and diagram descriptions (alt text, captions) are kept. Each document gets an ID derived from its content (`src/archguard/ingestion/html_document.py`).
2. **Load criteria.** The WAF criteria for each pillar are read from Neo4j using a query defined in configuration (`archguard/graph/criteria.py`).
3. **Evaluate.** Gemini rates each pillar on a 0–4 rubric and must quote the document as evidence.
4. **Verify the evidence.** Code checks that every quote actually exists in the document. If none can be verified, the rating is capped at "Mentioned".
5. **Aggregate.** Code turns ratings into pillar scores and a weighted overall score.
6. **Rank recommendations.** Code orders them by how big the gap is, how important the pillar is, and the stated priority.

**Key message:** the AI only does step 3. Steps 4–6 are plain code, so the same AI output always produces the same score.

---

## 4. How a score is calculated (worked example)

**Rubric (configurable):**

| Level | Label | Meaning |
|---|---|---|
| 0 | Not addressed | Not mentioned |
| 1 | Mentioned | Named, no design detail |
| 2 | Partially designed | Some mechanisms, notable gaps |
| 3 | Addressed | Concrete mechanisms and services |
| 4 | Exemplary | Plus measurable targets, validation and review |

**From level to scores:**
- Pillar score = level ÷ 4 × 100.
- Overall score = weighted average of the pillars. Security and Reliability have weight 1.5; the other pillars have weight 1.

**Example** (the fraud-detection sample, scored with the keyword baseline):

| Pillar | Score | Weight |
|---|---|---|
| Operational excellence | 25 | 1 |
| Security | 100 | 1.5 |
| Reliability | 50 | 1.5 |
| Cost | 25 | 1 |
| Performance | 50 | 1 |
| Sustainability | 25 | 1 |

(25 + 150 + 75 + 25 + 50 + 25) ÷ 7 = **50.0**

An alternative "minimum gate" method is also available. With it, one very weak pillar caps the overall score, so a strong Cost score can't hide a failing Security design.

---

## 5. Why the results can be trusted

| Concern | How it's handled |
|---|---|
| The AI invents evidence | Quotes are checked against the document text; unverified quotes are dropped and the rating is capped |
| Scores vary between runs | Temperature 0, fixed rubric, totals computed in code, and results cached per document |
| "Which version produced this score?" | Every report records the profile ID and hash, the knowledge-graph version (a hash of the criteria) and the model |
| Different results in different tools | CLI, agent and future MCP clients all call the same functions |
| Sensitive data | Vertex AI can be used for enterprise data controls; files can only be loaded from an approved folder |
| Documents for other clouds | The AI is instructed to flag them and to score conceptual alignment only |

---

## 6. Built to change: configuration instead of code

The knowledge graph **will be fine-tuned**, so everything that is likely to change lives in **scoring profiles** (JSON files under `archguard/config/scoring/`):
- the knowledge-graph query that selects the criteria;
- the pillars, their weights, and which ones are optional;
- the rubric levels and their descriptions;
- the scoring method: Gemini (`llm_rubric`), keyword-only (`keyword`), or a mix that sends Gemini only the relevant sections (`hybrid`);
- the aggregation method (weighted mean or minimum gate);
- the evidence rules and recommendation limits.

**What this means in practice:**
- A profile can inherit another and change only a few settings.
- When the graph is extended with principles and recommendations as separate nodes, only a new profile and query are needed. The scoring code stays the same.
- New scoring methods can be added and referenced by name in a profile.
- Several profiles can run side by side, for example to compare an old and a new graph.

---

## 7. Google Gemini API vs the ADK framework

**Decision: use both, each for what it does best.**

| Job | Gemini API (google-genai) | ADK agent framework |
|---|---|---|
| Scoring each pillar | ✔ one structured call per pillar | ✘ an agent loop adds cost and variability |
| Totals, weights, evidence checks | Plain code (no AI) | Plain code (no AI) |
| Conversation and follow-up questions | | ✔ |
| File upload, session state, web UI | | ✔ (`adk web` now, an API server later) |
| Multi-agent setups later | | ✔ |

**Efficiency measures already built in:**
- Pillars are scored in parallel.
- Large documents are cached once and reused across all pillar calls, so they aren't paid for 6–8 times.
- A cheaper Flash model does the scoring. A more capable Pro model is used only for an optional final improvement plan.
- Structured JSON output means no fragile text parsing.
- Results are cached, so follow-up questions in the agent trigger no new scoring.
- Uploaded HTML is processed before it reaches the model, so only a short reference is sent and the full document isn't resent every turn.

---

## 8. Ready to become MCP services

Seven functions form the public contract:
- `ingest_document`
- `list_scoring_profiles`
- `list_criteria_groups`
- `get_criteria`
- `score_document`
- `assess_group`
- `suggest_improvements`

They are already in MCP-ready form:
- typed parameters and descriptions;
- plain JSON in and out;
- they pass a document ID around instead of the full document;
- they have no dependency on ADK or MCP.

A test enforces these rules. Publishing them as MCP services later is a small wrapper and needs no changes to the logic.

---

## 9. Current status and evidence

- **Tests:** 134 automated tests pass. Gemini is mocked and Neo4j is replaced by a fake driver.
- **Sample documents:** four samples, with expected results in `data/input-documents/samples/expected_alignment.json`.
- **Offline run:** the keyword baseline was run against the real Neo4j graph. The order matches expectations:

  | Sample | Score |
  |---|---|
  | Retail platform (well aligned) | 100 |
  | Fraud-detection service (gaps) | 50 |
  | Analytics pipeline (gaps) | 32.1 |
  | AWS architecture | 28.6 |

- **Agent:** the web UI loads the agent and creates sessions.

---

## 10. Limitations to state openly

1. **Gemini scoring hasn't been run on real documents yet.** It needs an API key, and calibrating it against the expected results is the next step.
2. **The graph is now the ceiling.** The knowledge graph goes down to principles, recommendations and products (1,083 nodes, 1,713 relationships, extracted by Gemini, not yet reviewed by a person). The new `waf-checklist-v1` profile scores against its 176 pillar recommendations in one Gemini call, so recommendations the extraction missed cannot be assessed, and organisational items (culture, training) will usually score 0 for architecture documents. The default profile still scores one criterion per pillar.
3. **The keyword baseline is coarse.** It detects whether a topic is mentioned, not whether the design is good. For example, it gave the analytics sample security credit for mentioning a service-account key that the document stores insecurely. It's meant for offline checks, not for decisions.
4. **Proof-of-concept setup.** Documents and results are kept in memory, there's no authentication, and `adk web` is a developer UI.
5. **Data handling.** Document content is sent to Gemini; Vertex AI is recommended for confidential designs.

---

## 11. Roadmap and what to ask the board for

**Next phases:**
1. **Calibrate** Gemini scoring against the sample documents and a few real reviewed designs.
2. **Calibrate the checklist profile** (`waf-checklist-v1`, one Gemini call, scores and recommendations from the graph) against the samples, decide on item exclusions, and then make it the default. Re-extract sections 1, 10 and 11 with the tightened extraction prompt.
3. **Publish** the functions as MCP services and add authentication.
4. **Productionise:** a custom UI on ADK's API server, stored assessment history, and multi-agent reviews (one specialist per pillar).

**Decisions to request:**
- Approval of **Vertex AI** as the Gemini backend for enterprise data.
- Approval to run a **pilot** on a set of past, already-reviewed designs, to compare the tool's scores with the board's own judgements.
- An **owner** for maintaining the knowledge graph and the scoring profiles (weights and rubric are governance decisions).

---

## 12. Likely questions from the board

- **"Can the AI make up a good score?"** Not without verifiable quotes. Unsupported ratings are capped at "Mentioned", and the totals are computed in code.
- **"Will two runs give different scores?"** Gemini output can vary slightly. Temperature 0, the fixed rubric and caching keep it stable, and every report records the versions used. The pilot should measure the variance.
- **"Who decides the weights?"** The board can. They live in a reviewed JSON profile, not in code.
- **"What about AWS or Azure designs?"** They are flagged and scored for conceptual alignment only. A profile for another framework could be added later.
- **"Does it replace the review board?"** No. It's a pre-screening and consistency aid that gives reviewers evidence and gaps before the meeting.

---

## Code references for a deep dive

Engine paths are relative to `.apm/skills/waf-assess/scripts/`.

- `archguard/scoring/engine.py`: the pipeline.
- `archguard/config/scoring/waf_pillar_v1.json`: the governance settings (rubric, weights, criteria query).
- `archguard/tools/assessment_tools.py`: the MCP-ready contract.
- `archguard/mcp_server.py` and `.apm/agents/waf-assessor.agent.md`: the MCP server and the agent (the ADK agent described in this briefing was replaced by the APM package).
- `docs/reference/waf-assessment-implementation-plan.md`: the full implementation plan.
