---
description: Get prioritized Well-Architected Framework improvements for an architecture document assessed with ArchGuard.
input:
  - path: "Path of the HTML architecture document (skip if it was already assessed in this conversation)"
  - pillar: "Optional pillar ID, for example sec-5 (Security) or sec-6 (Reliability); empty for all pillars"
---

Use the waf-assess skill to produce an improvement plan for `${input:path}`.

1. If the document has not been assessed in this conversation, call `ingest_document` with
   `path="${input:path}"` and then `score_document` once with `profile_id="waf-checklist-v1"`.
2. Call `suggest_improvements` with the `document_id` and, if given, `group_id="${input:pillar}"`.
3. If a pillar was given, also call `assess_group` for it and list the evidenced items and the gaps.
4. Present the recommendations ranked as returned, with the pillar, the framework reference, the
   summary and the recommended Google Cloud products.

Report only what the tools return.
