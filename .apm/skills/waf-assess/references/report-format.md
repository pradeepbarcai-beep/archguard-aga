# Presenting an assessment

1. **Header:** document title, overall score out of 100, and the profile, evaluator and model that
   produced it (all in the `score_document` result).
2. **Pillar table:**

   | Pillar | Score | Level | Evidenced items |
   |---|---|---|---|
   | Security, privacy, and compliance (`sec-5`) | 42 | Partially designed | 11/26 |

   Each entry of `group_scores` has `name`, `group_id`, `score` and `level_label`. Evidenced items
   come from the group's `subgroups` (sum of `evidenced` / sum of `total`); show `-` when a profile
   has no subgroups.
3. **Top recommendations** (up to five, from `recommendations`): `title`, pillar (`group_id`),
   `priority`, `detail` (which names the recommended Google Cloud products when the graph has them),
   and the framework reference (`criterion_id`) for checklist profiles.
4. **Caveats:** if the document targets another cloud provider (only possible when the Google Cloud
   policy is disabled), say that the scores reflect conceptual alignment with Google Cloud practices.

Keep the answer concise and structured. `run_assessment.py --format markdown` prints the same layout.
