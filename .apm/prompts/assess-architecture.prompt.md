---
description: Assess a Google Cloud architecture document against the Well-Architected Framework with ArchGuard.
input:
  - path: "Path of the HTML architecture document, relative to the project root (or ARCHGUARD_DOCUMENT_ROOT)"
  - profile: "Scoring profile, for example waf-checklist-v1 (default) or waf-pillar-keyword-v1 (offline)"
---

Use the waf-assess skill to assess the architecture document `${input:path}` against the Google Cloud
Well-Architected Framework.

1. Call `ingest_document` with `path="${input:path}"`.
2. Call `score_document` once with the returned `document_id` and `profile_id="${input:profile}"`
   (use `waf-checklist-v1` if no profile was given).
3. Present the overall score out of 100, the pillar table (score, level, evidenced/total items), the
   top five recommendations with their framework references, and the profile, evaluator and model.

Report only what the tools return. If the document is rejected because it is not a Google Cloud
architecture, explain the policy.
