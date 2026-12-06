# ArchGuard Assessment User Guide

This guide covers how to assess software architecture documents against the Google Cloud Well-Architected Framework (WAF) using ArchGuard.

---

## 1. Input Document Requirements

ArchGuard enforces strict guardrails before evaluating documents:
- **Format**: HTML documents containing architectural text, sections, and figures (`.html` or `.htm`).
- **Cloud Provider Scope**: The architecture must describe a **Google Cloud** workload.
- **Service Marker Requirement**: The document must explicitly reference at least two Google Cloud services (e.g., *Google Kubernetes Engine (GKE)*, *Cloud Spanner*, *Cloud KMS*, *Cloud Storage*, *BigQuery*, *Cloud Armor*). Documents for other clouds (e.g. AWS or Azure) are rejected deterministically.
- **Root Directory**: Paths are resolved relative to `ARCHGUARD_DOCUMENT_ROOT` (defaults to the current working directory).

---

## 2. Assessment Modes & Profiles

ArchGuard supports multiple scoring profiles depending on speed and LLM availability:

| Profile | Mode | LLM Calls | Description |
|---|---|---|---|
| `waf-checklist-v1` *(Default)* | Online | 1 call | Evaluates architecture against 176+ WAF checklist criteria using Neo4j or embedded Kùzu and Gemini. Extracts verbatim evidence, computes pillar scores, and generates prioritized recommendations. |
| `waf-pillar-keyword-v1` | Offline | 0 calls | Keyword & entity matching against WAF concepts. No external API key required. |
| `waf-pillar-single-call-v1` | Online | 1 call | Fast pillar-level evaluation without granular item-level checklists. |

---

## 3. Running an Assessment

### Option A: Using Claude Code Commands & Agent
If installed with `--target claude`, you can invoke the custom commands:
```text
/assess-architecture path="docs/my-architecture.html" profile="waf-checklist-v1"
/waf-improvements path="docs/my-architecture.html" pillar="Security"
```
Or interact directly with the `waf-assessor` agent.

### Option B: Using the MCP Tools
When Claude Code or any MCP-enabled harness is running, the agent invokes these tools:
1. `ingest_document(path="path/to/doc.html")` -> returns `document_id`.
2. `score_document(document_id=..., profile_id="waf-checklist-v1")` -> returns full assessment score and pillar breakdown.
3. `assess_group(document_id=..., group_id="sec-5")` -> detailed analysis for a specific pillar (e.g., `sec-5` for Security).
4. `suggest_improvements(document_id=..., pillar="Security")` -> prioritized action items.

### Option C: Standalone CLI
Run assessments directly without an agent:
```bash
# Output formatted Markdown report
.archguard/venv/bin/python <skills-dir>/waf-assess/scripts/run_assessment.py \
  --path docs/architecture.html \
  --profile waf-checklist-v1

# Output machine-readable JSON
.archguard/venv/bin/python <skills-dir>/waf-assess/scripts/run_assessment.py \
  --path docs/architecture.html \
  --profile waf-checklist-v1 \
  --format json
```

---

## 4. Understanding the Report

A standard ArchGuard assessment report includes:
1. **Overall Score**: Weighted score out of 100 based on all 6 core pillars.
2. **Pillar Breakdown**:
   - Operational Excellence (`sec-4`)
   - Security, Privacy, and Compliance (`sec-5`)
   - Reliability (`sec-6`)
   - Cost Optimization (`sec-7`)
   - Performance Optimization (`sec-8`)
   - Sustainability (`sec-9`)
3. **Maturity Level**: Categorized as *Initial*, *Developing*, *Proficient*, or *Exemplary*.
4. **Verbatim Evidence Citations**: Exact text quoted from your architecture document that satisfies criteria.
5. **Identified Gaps & Actionable Recommendations**: Specific GCP services and design patterns to address missing areas.

---

## 5. Verifying Evidence

To prevent AI hallucination, ArchGuard requires all positive findings to have verbatim evidence. You can independently verify any finding:
```bash
.archguard/venv/bin/python <skills-dir>/waf-assess/scripts/verify_evidence.py \
  --path docs/architecture.html \
  --quote "All data is encrypted at rest with customer-managed encryption keys (CMEK)"
```
