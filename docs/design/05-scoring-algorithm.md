# 05. Scoring Algorithm

## 5.1 Pipeline overview

```mermaid
flowchart LR
    A[ParsedDocument] --> B[resolve_group_ids]
    B --> C[load_criteria<br/>provider from profile]
    C --> D[Evaluator<br/>llm_rubric · graph_checklist · hybrid · keyword]
    D --> E[apply_evidence_policy<br/>per criterion]
    E --> F[criterion → group<br/>aggregator]
    F --> G[group → overall<br/>aggregator]
    E --> H[rank_recommendations]
    G --> I[AssessmentReport]
    H --> I
    H -. optional .-> J[synthesize_improvement_plan]
    J -.-> I
    style D fill:#fff3cd
    style J fill:#fff3cd
```

Only the highlighted steps can call an LLM. Everything else is deterministic.

## 5.2 Group selection (`engine.resolve_group_ids`)

- **No groups requested:** every group in the profile with `optional = false`. In the default profile that is `sec-4` to `sec-9`.
- **Groups requested:** they are validated against the profile (an unknown ID raises `ValueError`) and deduplicated, keeping their order.

## 5.3 Rubric

The rubric is defined in the profile and must have contiguous integer levels starting at 0. Default:

| Level | Label | Description (sent to the LLM) |
|---|---|---|
| 0 | Not addressed | The document does not mention this concern. |
| 1 | Mentioned | The concern is named but without design detail or mechanisms. |
| 2 | Partially designed | Some mechanisms are described, but there are notable gaps or risky choices. |
| 3 | Addressed | Concrete mechanisms and Google Cloud services are specified for the concern. |
| 4 | Exemplary | Concrete mechanisms plus measurable targets, validation, and ongoing review processes. |

`max_level` is the value of the last level. `label_for(x)` returns the label of the level nearest to `x`.

## 5.4 Evaluators

### 5.4.1 `llm_rubric` (default)

1. Batch the criteria by `evaluator.batch`:
   - `per_group`: one batch per `group_id`, which today means one call per pillar;
   - `per_criterion`: one batch per criterion;
   - `single_call`: one batch containing all criteria.
2. For each batch, send `[document, criteria prompt]`, or only `[criteria prompt]` when the document is in a context cache, together with the system instruction (see [06](06-llm-integration.md)).
3. The response is parsed into `BatchAssessmentOut`.
4. Mapping:
   - the result is matched to its criterion by `criterion_id` (the first occurrence wins);
   - a criterion with no assessment gets level 0 and `evidence_verified = False`;
   - the level is clamped to `[0, max_level]`;
   - empty gaps and recommendations without a title are dropped.

### 5.4.2 `hybrid`

The same as `llm_rubric`, except for which sections each batch receives:
- **Terms:** the group's `keywords`, plus every word longer than 3 characters in the criterion title.
- **Section relevance:** the number of terms found at a word start in the normalised section title and text.
- **Selection:** the top `options.top_k_sections` (default 6) sections with relevance > 0, kept in document order. If none match, the first `top_k` sections are used.
- **No shared cache**, because each batch receives a different excerpt.

### 5.4.3 `keyword` (no LLM)

For each criterion:
1. `keywords` = the group's keywords from the profile, or the title words longer than 3 characters if the profile lists none.
2. A keyword matches when its normalised form occurs at the start of a word in the normalised document text. For example, `autoscal` matches "autoscaling".
3. `coverage = matched / total`.
4. `level = number of thresholds with coverage ≥ threshold`, capped at `max_level`. The thresholds are `evaluator.options.level_thresholds` (one per level from 1 to max), or evenly spaced `i/(max+1)` if not set.
5. **Evidence:** the first sentence in the document containing each matched keyword, up to 3 distinct sentences, copied verbatim.
6. **Gaps:** one line listing the missing keywords.
7. **Recommendations:** one "Address '<keyword>'" item per missing keyword (up to `max_per_group`) when `level < max_level`. Priority: `high` for level ≤ 1, `medium` for level 2, otherwise `low`.

Limitation: the keyword evaluator detects **mentions**, not quality. A sentence describing a bad practice still counts as a match.

### 5.4.4 `graph_checklist` (`waf-checklist-v1`, one LLM call)

Each criterion is one checklist item from the knowledge graph: a WAF `Recommendation`, or a principle that has none. Its `subgroup` is the principle name, and its weight is 1 / (items in the principle), so every principle has the same weight in its pillar.

1. Batch the criteria by `evaluator.batch` (`single_call` in the shipped profile, so one call; `per_group` gives one call per pillar).
2. Send `[document, checklist]` with a static system instruction. The checklist is grouped by group and subgroup, one line per item: `- [sec-6.8.2.1] name: summary Products: …`. No context cache is used.
3. The response is parsed into `ChecklistOut`: a sparse list of `{item_id, level, quote, section_id}`, only for items at level ≥ 1.
4. Mapping:
   - findings for unknown `item_id`s are ignored, the first finding per item wins, and levels are clamped to `[0, max_level]`;
   - an item without a finding gets level 0;
   - rationale: `<label>: "<quote>"`, or "No evidence in the document.";
   - gaps: `<name> (<id>) is not evidenced in the document.` (level 0) or `… is only <label>.` (below the maximum);
   - recommendations (below the maximum): the graph item itself, with `title` = item name, `detail` = item text, `criterion_id` = WAF ID, priority `high` at level 0 and `medium` otherwise.

The shipped profile sets `cap_level_without_evidence = 0`, so an item whose quote is not found in the document scores 0. Nothing after the single call uses an LLM.

## 5.5 Evidence policy (`evidence.apply_evidence_policy`)

```mermaid
flowchart TD
    S[CriterionResult from evaluator] --> N["normalise quote and document:<br/>lowercase, punctuation/whitespace → single space"]
    N --> Q{"quote length ≥ 12 chars<br/>and contained in document?"}
    Q -- yes --> K["keep as verified Evidence.<br/>Blank section_id if unknown"]
    Q -- no --> X[drop quote]
    K --> R{any verified quote?}
    X --> R
    R -- yes --> OK["level unchanged.<br/>evidence_verified = true"]
    R -- no --> P{require_verbatim_quote?}
    P -- yes --> CAP["level = min(level, cap_level_without_evidence)<br/>(default 1)"]
    P -- no --> KEEP[level unchanged]
    CAP --> V["evidence_verified = (level == 0)"]
    KEEP --> V
```

Effect: an LLM cannot score above "Mentioned" unless it gives at least one quote that really appears in the document.

## 5.6 Aggregation

Both levels of the roll-up use a registered aggregator over `(value, weight)` pairs, with values in `[0, 1]`.

| Strategy | Formula |
|---|---|
| `weighted_mean` | `Σ(wᵢ·vᵢ) / Σwᵢ`. Returns 0 if there are no items or `Σw ≤ 0`. |
| `min_gate` | `min(weighted_mean, min(vᵢ where wᵢ > 0) + gate_margin / scale)`. Default `gate_margin = 40`. |

**Level 1: criterion → group** (`aggregation.criterion_to_group`)
- `vᵢ = level / max_level`; `wᵢ = Criterion.weight`.
- `group.score = round(value × scale, 1)`.
- `group.level_label = rubric.label_for(value × max_level)`.

**Level 2: group → overall** (`aggregation.group_to_overall`)
- The pool is the groups whose `kind` is in `include_kinds_in_overall` (default `["pillar"]`). If no group qualifies (for example, only a perspective was requested), all assessed groups are used.
- `vᵢ = group.score / scale`; `wᵢ = GroupConfig.weight`.
- `overall_score = round(value × scale, 1)`.

## 5.7 Recommendation ranking (`recommendations.rank_recommendations`)

```
gap        = (max_level − level) / max_level          # 0 when level is the maximum
rank_score = round(gap × group_weight × PRIORITY_VALUES[priority], 4)   # high=3, medium=2, low=1
```

1. Deduplicate by normalised title, keeping the copy with the highest `rank_score`.
2. Sort by `rank_score` (descending), then by the group's position in the profile, then by `criterion_id` in natural ToC order (`sec-6.8` before `sec-6.10`), then by title.
3. Keep at most `max_per_group` per group and `max_total` in total.

**Optional synthesis.** Only when `recommendations.synthesize_plan = true` and `ARCHGUARD_SYNTHESIS_MODEL` is set: one Gemini call receives the title, the overall and group scores, and the ranked list (not the document). It returns `ImprovementPlanOut`, rendered as "summary + numbered steps".

## 5.8 Worked example

The analytics sample scored with `waf-pillar-single-call-v1`, as in the observed run:

| Group | Level | v = level/4 | Score | Weight | w·v |
|---|---|---|---|---|---|
| sec-4 Operational excellence | 2 | 0.50 | 50.0 | 1.0 | 0.500 |
| sec-5 Security | 1 | 0.25 | 25.0 | 1.5 | 0.375 |
| sec-6 Reliability | 1 | 0.25 | 25.0 | 1.5 | 0.375 |
| sec-7 Cost | 3 | 0.75 | 75.0 | 1.0 | 0.750 |
| sec-8 Performance | 3 | 0.75 | 75.0 | 1.0 | 0.750 |
| sec-9 Sustainability | 2 | 0.50 | 50.0 | 1.0 | 0.500 |
| **Total** | | | | **7.0** | **3.250** |

Overall = 3.250 / 7.0 = 0.4643 → **46.4**.

With `min_gate` (margin 40), the overall would be min(46.4, 25 + 40) = 46.4. A margin of 15 would cap it at **40.0**.

A high-priority Security recommendation ranks at (4 − 1)/4 × 1.5 × 3 = **3.375**. A high-priority Operational excellence one ranks at (4 − 2)/4 × 1.0 × 3 = **1.5**.

## 5.9 Extension points (no code changes in the engine)

| Change | How |
|---|---|
| New weights, rubric, pillar set, limits | Edit or add a profile (it can `extends` the default) |
| Finer-grained graph (principles, recommendations) | New profile whose `criteria.query` returns one row per criterion (contract in [04](04-data-and-configuration.md)); `waf_checklist_v1.json` is an example |
| New evaluator, aggregator or provider | Implement the protocol and register it (`register_evaluator("name")` etc.), then reference the name in a profile |
| A/B comparison | Run two profiles. Each report records its `profile_hash` and `graph_version`. |
