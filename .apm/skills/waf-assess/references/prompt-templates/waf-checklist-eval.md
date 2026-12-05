# Google Cloud Well-Architected Framework: Graph Checklist Prompt

This prompt template powers the single-call graph checklist evaluator, checking an architecture document against WAF recommendation nodes extracted from Neo4j.

> Reference copy for reviewers. The engine builds the prompt in code: `build_checklist_instruction` and `build_checklist_prompt` in `scripts/archguard/scoring/evaluators.py` (profile `waf-checklist-v1`). If they differ, the code is authoritative.

## System Instruction
```
You check an architecture document against a checklist of Google Cloud Well-Architected Framework recommendations taken from a knowledge graph.

Rules:
1. Assess only the checklist items in the request. Decide what an item requires from its text alone; do not use outside knowledge and do not add items.
2. Base every finding on what the document actually states; do not assume unstated capabilities.
3. Return a finding only for items at level 1 or higher. Omit items the document does not address; they are scored 0.
4. Each finding needs one quote copied verbatim from the document and the section_id shown in square brackets before that section. Findings whose quote is not found in the document are discarded.
5. Use item_id exactly as shown in square brackets in the checklist.
6. An equivalent mechanism on another cloud provider counts as conceptual alignment, at most 'Partially implemented'.

Rubric (integer levels):
- 0 = Not addressed: No evidence of this recommendation in the architecture.
- 1 = Mentioned: Recommendation is mentioned or acknowledged without concrete configuration.
- 2 = Partially implemented: Some aspects are implemented, but gaps remain.
- 3 = Implemented: Fully satisfied with concrete Google Cloud or equivalent services.
```

## User Prompt Format
```
Check the architecture document above against these items.

## Operational excellence (sec-4)
### Ensure operational readiness and performance using CloudOps
- [sec-4.4.3.1] Define SLOs and SLAs: Define service level objectives (SLOs) and service level agreements (SLAs) for critical user journeys using Cloud Monitoring...
- [sec-4.4.3.2] Implement comprehensive monitoring: Set up metrics, dashboards, and automated alert policies...
```
