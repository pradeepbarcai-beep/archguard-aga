# Scoring profiles

Profiles are JSON files in `scripts/archguard/config/scoring/`. Select one with the `profile_id`
argument of the tools (or `--profile` of `run_assessment.py`).

| Profile | Evaluator | Gemini calls | Use |
|---|---|---|---|
| `waf-checklist-v1` | `graph_checklist` | 1 | Default for assessments. Checks the document against every WAF recommendation in the knowledge graph; quotes are verified deterministically. |
| `waf-pillar-v1` | `llm_rubric` | 6 | One rubric evaluation per pillar (0-4 levels: Not addressed, Mentioned, Partially designed, Addressed, Exemplary). Engine default when no profile is given. |
| `waf-pillar-single-call-v1` | `llm_rubric` | 1 | Fast smoke test that scores all pillars in one call. |
| `waf-pillar-keyword-v1` | `keyword` | 0 | Offline, deterministic keyword coverage baseline. Needs Neo4j but no Gemini access. |

## Pillars and perspectives

| ID | Group |
|---|---|
| `sec-4` | Operational excellence |
| `sec-5` | Security, privacy, and compliance |
| `sec-6` | Reliability |
| `sec-7` | Cost optimization |
| `sec-8` | Performance optimization |
| `sec-9` | Sustainability |
| `sec-10` | AI and ML perspective (optional, on request) |
| `sec-11` | Financial services perspective (optional, on request) |

## Checklist profiles

With an evaluator of `graph_checklist`, a score is the share of framework recommendations from the
knowledge graph that the document evidences with verbatim quotes. Each group lists its principles
(subgroups) with evidenced/total items. A recommendation's `criterion_id` is its framework reference
(for example `sec-6.8.2.1`); cite it when presenting the recommendation. For these profiles
`assess_group` returns the principles, the evidenced items with their quotes, and the items that are
not evidenced.
