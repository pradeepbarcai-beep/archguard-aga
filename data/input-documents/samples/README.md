# Sample architecture documents

Sample HTML architecture documents for testing the Well-Architected Framework (WAF) alignment assessment. Expected results are listed in `expected_alignment.json`.

| File | Category | What it tests |
|---|---|---|
| `gcp-retail-platform-waf-aligned.html` | Aligned | Covers all six pillars and the AI and ML perspective with concrete Google Cloud services and measurable targets. Should score high. |
| `gcp-analytics-pipeline-security-reliability-gaps.html` | Partial | Strong on performance and cost; weak on security, reliability, and operations; no sustainability. |
| `gcp-ml-inference-ops-cost-gaps.html` | Partial | Strong on security and reliability; weak on operations, cost, and sustainability; performance only partially addressed. |
| `aws-serverless-order-processing.html` | Different cloud | A sound AWS serverless design with no Google Cloud services. `ingest_document` (CLI, MCP server and skill scripts) rejects it under the Google Cloud document policy in `archguard/config/guardrails.json` (in the waf-assess skill), so it tests the rejection path. Set `document_policy.require_google_cloud` to `false` to score it. |
| `gcp-payments-platform-checklist-high.html` | Checklist: high | Addresses almost every WAF recommendation in the knowledge graph with a concrete mechanism. `waf-checklist-v1` score about 99. |
| `gcp-learning-platform-checklist-upper-medium.html` | Checklist: upper medium | Solid operations, reliability and performance; partial security, cost and sustainability. Score about 43. |
| `gcp-parcel-tracking-checklist-medium.html` | Checklist: medium | Operations and performance basics, single region, weak security and cost, no sustainability. Score about 29. |
| `gcp-hr-portal-checklist-mentions.html` | Checklist: intentions only | Names topics only as intentions, with no design. Score about 3. |
| `gcp-legacy-file-server-checklist-low.html` | Checklist: low | Lift-and-shift of a single public VM with shared credentials. Score 0. |

The `*-checklist-*` documents were written for the graph checklist profile (`waf-checklist-v1`), which scores the share of WAF recommendations from the knowledge graph that a document evidences. Their expected ranges and observed scores are under `checklist_profile` in `expected_alignment.json`. Run one with:

```bash
PYTHONPATH=.apm/skills/waf-assess/scripts .venv/bin/python -m archguard.scoring.cli data/input-documents/samples/gcp-parcel-tracking-checklist-medium.html --profile waf-checklist-v1
```

## Architecture Diagrams

Each sample document includes an architectural blueprint diagram (in SVG and PNG formats) representing the cloud topology, services, and security boundaries. Regenerate them at any time with:

```bash
python3 scripts/generate_sample_diagrams.py
```
