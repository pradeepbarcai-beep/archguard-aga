"""Evaluator strategies that assign rubric levels to criteria.

- ``LlmRubricEvaluator``: Gemini structured output, grounded on the criteria
  from the knowledge graph and the rubric from the profile.
- ``KeywordEvaluator``: deterministic keyword coverage with no LLM, used as an
  offline baseline and for tests.
- ``HybridEvaluator``: keyword relevance chooses the most relevant document
  sections per group, then Gemini scores only those sections (fewer tokens).
- ``GraphChecklistEvaluator``: one Gemini call reports verbatim evidence for
  knowledge-graph checklist items; everything else is built from the graph.

All evaluators implement ``evaluate(document, criteria, profile)`` and return an
``EvaluationOutput``.
"""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Dict, List, Optional, Protocol, Sequence, Tuple

from archguard.config.settings import get_assessment_settings, get_llm_settings
from ..ingestion.html_document import DocumentSection, ParsedDocument
from . import gemini_client
from .evidence import normalize_for_match
from .llm_schemas import BatchAssessmentOut, ChecklistFindingOut, ChecklistOut, CriterionAssessmentOut
from .models import Criterion, CriterionResult, EvaluationOutput, Evidence, Recommendation
from .profile import GroupConfig, ScoringProfile


_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")


class Evaluator(Protocol):
    def evaluate(
        self, document: ParsedDocument, criteria: Sequence[Criterion], profile: ScoringProfile
    ) -> EvaluationOutput:
        """Assign a rubric level to every criterion."""


# ---------------------------------------------------------------------------
# LLM rubric evaluator
# ---------------------------------------------------------------------------


class LlmRubricEvaluator:
    """Score criteria with Gemini using the profile's rubric.

    Criteria are batched according to ``evaluator.batch`` (``per_group`` by
    default, so each pillar is one call). Batches run concurrently, and the
    document goes first in each prompt so Gemini can reuse it as a cached
    prefix.
    """

    name = "llm_rubric"

    def __init__(
        self,
        generate: Optional[Callable[..., Tuple[BatchAssessmentOut, Dict[str, int]]]] = None,
        cache: Optional[Callable[..., Optional[str]]] = None,
        delete_cache: Optional[Callable[[Optional[str]], None]] = None,
    ) -> None:
        # Callables are injectable for tests; by default they are resolved at
        # call time so patching ``gemini_client`` also works.
        self._generate = generate
        self._cache = cache
        self._delete_cache = delete_cache

    def evaluate(
        self, document: ParsedDocument, criteria: Sequence[Criterion], profile: ScoringProfile
    ) -> EvaluationOutput:
        if not criteria:
            return EvaluationOutput(results=())
        model = profile.evaluator.model or get_llm_settings().model
        system_instruction = build_system_instruction(profile)
        batches = batch_criteria(criteria, profile.evaluator.batch)

        # Context caching only pays off when the same document is sent several times.
        cache_name = None
        if profile.evaluator.use_context_cache and len(batches) > 1 and self._shares_document():
            cache_name = (self._cache or gemini_client.cache_document)(
                render_document(document.sections),
                model=model,
                system_instruction=system_instruction,
            )

        def run(batch: Sequence[Criterion]) -> Tuple[BatchAssessmentOut, Dict[str, int]]:
            prompt = build_criteria_prompt(batch, profile)
            if cache_name:
                contents = [prompt]
            else:
                contents = [self._document_for_batch(document, batch, profile), prompt]
            return (self._generate or gemini_client.generate_structured)(
                contents,
                BatchAssessmentOut,
                model=model,
                temperature=profile.evaluator.temperature,
                system_instruction=system_instruction,
                cached_content=cache_name,
            )

        try:
            workers = max(1, min(get_assessment_settings().llm_concurrency, len(batches)))
            with ThreadPoolExecutor(max_workers=workers) as pool:
                outputs = list(pool.map(run, batches))
        finally:
            if cache_name:
                (self._delete_cache or gemini_client.delete_cache)(cache_name)

        returned: Dict[str, CriterionAssessmentOut] = {}
        for batch_output, _ in outputs:
            for assessment in batch_output.assessments:
                returned.setdefault(assessment.criterion_id, assessment)

        max_level = profile.rubric.max_level
        results = tuple(
            _to_result(criterion, returned.get(criterion.criterion_id), max_level, self.name)
            for criterion in criteria
        )
        usage = gemini_client.merge_usage(*(item_usage for _, item_usage in outputs))
        return EvaluationOutput(results=results, model=model, token_usage=usage)

    def _shares_document(self) -> bool:
        """True when every batch is sent the same full document (cacheable)."""
        return True

    def _document_for_batch(
        self, document: ParsedDocument, batch: Sequence[Criterion], profile: ScoringProfile
    ) -> str:
        return render_document(document.sections)


class HybridEvaluator(LlmRubricEvaluator):
    """Send each batch only the document sections most relevant to its groups."""

    name = "hybrid"

    def _shares_document(self) -> bool:
        # Each batch gets different sections, so one shared cache does not apply.
        return False

    def _document_for_batch(
        self, document: ParsedDocument, batch: Sequence[Criterion], profile: ScoringProfile
    ) -> str:
        top_k = int(profile.evaluator.options.get("top_k_sections", 6))
        terms: List[str] = []
        for group_id in sorted({criterion.group_id for criterion in batch}):
            terms.extend(profile.criteria.group(group_id).keywords)
        for criterion in batch:
            terms.extend(word for word in normalize_for_match(criterion.title).split() if len(word) > 3)

        scored = [
            (_keyword_hits(normalize_for_match(f"{section.title} {section.text}"), terms), index, section)
            for index, section in enumerate(document.sections)
        ]
        relevant = [item for item in scored if item[0] > 0]
        chosen = sorted(relevant, key=lambda item: (-item[0], item[1]))[:top_k]
        # Keep the original document order so the excerpt still reads naturally.
        sections = [section for _, _, section in sorted(chosen, key=lambda item: item[1])]
        return render_document(sections or document.sections[:top_k])


# ---------------------------------------------------------------------------
# Keyword evaluator (no LLM)
# ---------------------------------------------------------------------------


class KeywordEvaluator:
    """Deterministic keyword coverage, mapped onto the rubric.

    A group's ``keywords`` come from the profile. Coverage is the share of
    those keywords found in the document. ``evaluator.options.level_thresholds``
    lists the minimum coverage for levels 1..max. Each keyword is matched at
    the start of a word, so ``autoscal`` matches ``autoscaling``.
    """

    name = "keyword"

    def evaluate(
        self, document: ParsedDocument, criteria: Sequence[Criterion], profile: ScoringProfile
    ) -> EvaluationOutput:
        max_level = profile.rubric.max_level
        thresholds = _thresholds(profile, max_level)
        sentences = _sentences(document)
        haystack = normalize_for_match(document.full_text)

        results = []
        for criterion in criteria:
            group = profile.criteria.group(criterion.group_id)
            keywords = list(group.keywords) or [
                word for word in normalize_for_match(criterion.title).split() if len(word) > 3
            ]
            found = [keyword for keyword in keywords if _keyword_hits(haystack, [keyword])]
            missing = [keyword for keyword in keywords if keyword not in found]
            coverage = len(found) / len(keywords) if keywords else 0.0
            level = min(max_level, sum(coverage >= threshold for threshold in thresholds))

            results.append(
                CriterionResult(
                    criterion_id=criterion.criterion_id,
                    group_id=criterion.group_id,
                    level=level,
                    max_level=max_level,
                    rationale=(
                        f"Keyword coverage {len(found)}/{len(keywords)} ({coverage:.0%}) for "
                        f"{group.name}. Found: {', '.join(found) or 'none'}."
                    ),
                    evidence=_keyword_evidence(sentences, found),
                    gaps=(f"No mention of: {', '.join(missing)}.",) if missing else (),
                    recommendations=_keyword_recommendations(
                        criterion, group, missing, level, max_level, profile.recommendations.max_per_group
                    ),
                    evaluator=self.name,
                    title=criterion.title,
                    subgroup=criterion.subgroup,
                )
            )
        return EvaluationOutput(results=tuple(results), model=None)


# ---------------------------------------------------------------------------
# Graph checklist evaluator (one LLM call, deterministic scoring)
# ---------------------------------------------------------------------------


class GraphChecklistEvaluator:
    """Check the document against knowledge-graph items in as few calls as possible.

    Every criterion is one checklist item from the graph (for example a WAF
    recommendation). Gemini only reports, for the items the document
    addresses, a rubric level with a verbatim quote. Items it does not return
    are level 0. Rationales, gaps and recommendations are built from the
    graph item itself, so they never depend on the model's prior knowledge.
    ``evaluator.batch`` is ``single_call`` (one call) or ``per_group``.
    """

    name = "graph_checklist"

    def __init__(
        self, generate: Optional[Callable[..., Tuple[ChecklistOut, Dict[str, int]]]] = None
    ) -> None:
        self._generate = generate

    def evaluate(
        self, document: ParsedDocument, criteria: Sequence[Criterion], profile: ScoringProfile
    ) -> EvaluationOutput:
        if not criteria:
            return EvaluationOutput(results=())
        model = profile.evaluator.model or get_llm_settings().model
        system_instruction = build_checklist_instruction(profile)
        document_text = render_document(document.sections)
        batches = batch_criteria(criteria, profile.evaluator.batch)

        def run(batch: Sequence[Criterion]) -> Tuple[ChecklistOut, Dict[str, int]]:
            return (self._generate or gemini_client.generate_structured)(
                [document_text, build_checklist_prompt(batch, profile)],
                ChecklistOut,
                model=model,
                temperature=profile.evaluator.temperature,
                system_instruction=system_instruction,
            )

        workers = max(1, min(get_assessment_settings().llm_concurrency, len(batches)))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            outputs = list(pool.map(run, batches))

        known = {criterion.criterion_id for criterion in criteria}
        findings: Dict[str, ChecklistFindingOut] = {}
        for batch_output, _ in outputs:
            for finding in batch_output.findings:
                item_id = finding.item_id.strip()
                if item_id in known:
                    findings.setdefault(item_id, finding)

        results = tuple(
            _checklist_result(criterion, findings.get(criterion.criterion_id), profile, self.name)
            for criterion in criteria
        )
        usage = gemini_client.merge_usage(*(item_usage for _, item_usage in outputs))
        return EvaluationOutput(results=results, model=model, token_usage=usage)


def build_checklist_instruction(profile: ScoringProfile) -> str:
    """Static system instruction for the checklist evaluator (identical for every document)."""
    levels = profile.rubric.levels
    rubric = "\n".join(f"- {level.value} = {level.label}: {level.description}" for level in levels)
    below_top = levels[-2].label if len(levels) > 1 else levels[-1].label
    return (
        "You check an architecture document against a checklist of Google Cloud "
        "Well-Architected Framework recommendations taken from a knowledge graph.\n"
        "Rules:\n"
        "1. Assess only the checklist items in the request. Decide what an item requires "
        "from its text alone; do not use outside knowledge and do not add items.\n"
        "2. Base every finding on what the document actually states; do not assume "
        "unstated capabilities.\n"
        "3. Return a finding only for items at level 1 or higher. Omit items the document "
        "does not address; they are scored 0.\n"
        "4. Each finding needs one quote copied verbatim from the document and the "
        "section_id shown in square brackets before that section. Findings whose quote "
        "is not found in the document are discarded.\n"
        "5. Use item_id exactly as shown in square brackets in the checklist.\n"
        "6. An equivalent mechanism on another cloud provider counts as conceptual "
        f"alignment, at most '{below_top}'.\n"
        f"Rubric (integer levels):\n{rubric}"
    )


def build_checklist_prompt(batch: Sequence[Criterion], profile: ScoringProfile) -> str:
    """Render the checklist grouped by group and subgroup, one line per item."""
    lines = ["Check the architecture document above against these items."]
    current_group = current_subgroup = None
    for criterion in batch:
        if criterion.group_id != current_group:
            current_group, current_subgroup = criterion.group_id, None
            lines.append(f"\n## {profile.criteria.group(criterion.group_id).name} ({criterion.group_id})")
        if criterion.subgroup and criterion.subgroup != current_subgroup:
            current_subgroup = criterion.subgroup
            lines.append(f"### {criterion.subgroup}")
        lines.append(f"- [{criterion.criterion_id}] {criterion.title}: {criterion.text}")
    return "\n".join(lines)


def _checklist_result(
    criterion: Criterion,
    finding: Optional[ChecklistFindingOut],
    profile: ScoringProfile,
    evaluator: str,
) -> CriterionResult:
    max_level = profile.rubric.max_level
    level = max(0, min(max_level, int(finding.level))) if finding else 0
    quote = finding.quote.strip() if finding else ""
    label = profile.rubric.label_for(level)
    reference = f"{criterion.title} ({criterion.criterion_id})"
    if level == 0:
        gaps: Tuple[str, ...] = (f"{reference} is not evidenced in the document.",)
    elif level < max_level:
        gaps = (f"{reference} is only {label.lower()}.",)
    else:
        gaps = ()
    recommendations: Tuple[Recommendation, ...] = ()
    if level < max_level:
        recommendations = (
            Recommendation(
                group_id=criterion.group_id,
                criterion_id=criterion.criterion_id,
                title=criterion.title,
                detail=criterion.text,
                priority="high" if level == 0 else "medium",
            ),
        )
    return CriterionResult(
        criterion_id=criterion.criterion_id,
        group_id=criterion.group_id,
        level=level,
        max_level=max_level,
        rationale=f'{label}: "{quote}"' if level and quote else "No evidence in the document.",
        evidence=(Evidence(quote=quote, section_id=finding.section_id.strip()),) if level and quote else (),
        gaps=gaps,
        recommendations=recommendations,
        evaluator=evaluator,
        title=criterion.title,
        subgroup=criterion.subgroup,
    )


# ---------------------------------------------------------------------------
# Prompt construction (shared by the LLM evaluators)
# ---------------------------------------------------------------------------


def build_system_instruction(profile: ScoringProfile) -> str:
    """System instruction with the rubric; identical for every batch (cache friendly)."""
    rubric = "\n".join(
        f"- {level.value} = {level.label}: {level.description}" for level in profile.rubric.levels
    )
    return (
        "You are a cloud architecture reviewer. You assess an architecture document "
        "against Google Cloud Well-Architected Framework criteria.\n"
        "Rules:\n"
        "1. Assess only against the criteria supplied in the request.\n"
        "2. Base every level on what the document actually states; do not assume "
        "unstated capabilities.\n"
        "3. Evidence quotes must be copied verbatim from the document, with the "
        "section_id shown in square brackets before each section.\n"
        "4. If the document targets another cloud provider, assess conceptual "
        "alignment and say so in the rationale; Google Cloud-specific "
        "recommendations should explain the Google Cloud equivalent.\n"
        "5. Recommendations must be specific, actionable changes to this architecture.\n"
        f"Rubric (integer levels):\n{rubric}"
    )


def build_criteria_prompt(batch: Sequence[Criterion], profile: ScoringProfile) -> str:
    """The per-batch part of the prompt: the criteria to assess."""
    criteria = [
        {
            "criterion_id": criterion.criterion_id,
            "group": profile.criteria.group(criterion.group_id).name,
            "title": criterion.title,
            "framework_guidance": criterion.text,
        }
        for criterion in batch
    ]
    return (
        "Assess the architecture document above against each of these criteria. "
        f"Return one assessment per criterion_id, with at most "
        f"{profile.recommendations.max_per_group} recommendations each.\n"
        f"Criteria:\n{json.dumps(criteria, indent=2)}"
    )


def render_document(sections: Sequence[DocumentSection]) -> str:
    """Render document sections with their IDs so the model can cite them."""
    body = "\n\n".join(
        f"[{section.section_id}] {section.title}\n{section.text}".strip() for section in sections
    )
    return f"ARCHITECTURE DOCUMENT:\n{body}"


def batch_criteria(criteria: Sequence[Criterion], mode: str) -> List[List[Criterion]]:
    """Group criteria into model calls according to the profile's batch mode."""
    if mode == "single_call":
        return [list(criteria)]
    if mode == "per_criterion":
        return [[criterion] for criterion in criteria]
    groups: Dict[str, List[Criterion]] = {}
    for criterion in criteria:
        groups.setdefault(criterion.group_id, []).append(criterion)
    return list(groups.values())


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _to_result(
    criterion: Criterion,
    assessment: Optional[CriterionAssessmentOut],
    max_level: int,
    evaluator: str,
) -> CriterionResult:
    if assessment is None:
        # The model skipped this criterion; score it as not assessed.
        return CriterionResult(
            criterion_id=criterion.criterion_id,
            group_id=criterion.group_id,
            level=0,
            max_level=max_level,
            rationale="The model did not return an assessment for this criterion.",
            evidence_verified=False,
            evaluator=evaluator,
            title=criterion.title,
            subgroup=criterion.subgroup,
        )
    return CriterionResult(
        criterion_id=criterion.criterion_id,
        group_id=criterion.group_id,
        # Clamp to the rubric range in case the model returns an out-of-range level.
        level=max(0, min(max_level, int(assessment.level))),
        max_level=max_level,
        rationale=assessment.rationale.strip(),
        evidence=tuple(Evidence(quote=item.quote, section_id=item.section_id) for item in assessment.evidence),
        gaps=tuple(gap.strip() for gap in assessment.gaps if gap.strip()),
        recommendations=tuple(
            Recommendation(
                group_id=criterion.group_id,
                criterion_id=criterion.criterion_id,
                title=item.title.strip(),
                detail=item.detail.strip(),
                priority=item.priority,
            )
            for item in assessment.recommendations
            if item.title.strip()
        ),
        evaluator=evaluator,
        title=criterion.title,
        subgroup=criterion.subgroup,
    )


def _keyword_hits(normalized_text: str, keywords: Sequence[str]) -> int:
    """Count keywords that occur at the start of a word in the normalized text."""
    hits = 0
    for keyword in keywords:
        needle = normalize_for_match(keyword)
        if needle and re.search(r"(?<!\w)" + re.escape(needle), normalized_text):
            hits += 1
    return hits


def _thresholds(profile: ScoringProfile, max_level: int) -> List[float]:
    configured = profile.evaluator.options.get("level_thresholds")
    if isinstance(configured, list) and len(configured) == max_level:
        return [float(value) for value in configured]
    # Default: evenly spaced coverage thresholds for levels 1..max.
    return [index / (max_level + 1) for index in range(1, max_level + 1)]


def _sentences(document: ParsedDocument) -> List[Tuple[str, str]]:
    """Return ``(section_id, sentence)`` pairs, verbatim from section text."""
    pairs = []
    for section in document.sections:
        for sentence in _SENTENCE_SPLIT.split(section.text):
            if sentence.strip():
                pairs.append((section.section_id, sentence.strip()))
    return pairs


def _keyword_evidence(sentences: Sequence[Tuple[str, str]], found: Sequence[str], limit: int = 3) -> Tuple[Evidence, ...]:
    evidence: List[Evidence] = []
    seen = set()
    for keyword in found:
        for section_id, sentence in sentences:
            if sentence not in seen and _keyword_hits(normalize_for_match(sentence), [keyword]):
                evidence.append(Evidence(quote=sentence, section_id=section_id))
                seen.add(sentence)
                break
        if len(evidence) >= limit:
            break
    return tuple(evidence)


def _keyword_recommendations(
    criterion: Criterion,
    group: GroupConfig,
    missing: Sequence[str],
    level: int,
    max_level: int,
    limit: int,
) -> Tuple[Recommendation, ...]:
    if level >= max_level:
        return ()
    priority = "high" if level <= 1 else "medium" if level == 2 else "low"
    return tuple(
        Recommendation(
            group_id=criterion.group_id,
            criterion_id=criterion.criterion_id,
            title=f"Address '{keyword}' for {group.name}",
            detail=(
                f"The document does not mention '{keyword}', which the {group.name} "
                "criteria expect. Describe how the architecture handles it, or record why it does not apply."
            ),
            priority=priority,
        )
        for keyword in missing[:limit]
    )


__all__ = [
    "Evaluator",
    "GraphChecklistEvaluator",
    "HybridEvaluator",
    "KeywordEvaluator",
    "LlmRubricEvaluator",
    "batch_criteria",
    "build_checklist_instruction",
    "build_checklist_prompt",
    "build_criteria_prompt",
    "build_system_instruction",
    "render_document",
]
