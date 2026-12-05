"""Run a full assessment: criteria -> evaluation -> evidence check -> aggregation.

Flow:
1. Load criteria for the requested groups from the profile's criteria provider.
2. Evaluate every criterion with the profile's evaluator (Gemini or keyword).
3. Verify evidence quotes against the document and cap unsupported levels.
4. Aggregate criterion levels into group scores and an overall score.
5. Rank recommendations (and optionally synthesise an improvement plan).

Steps 3-5 are deterministic Python, so the same evaluator output always
gives the same score.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence

from ..graph.criteria import criteria_version
from ..ingestion.html_document import ParsedDocument
from . import registry
from .evidence import apply_evidence_policy
from .gemini_client import merge_usage
from .models import AssessmentReport, Criterion, CriterionResult, GroupScore
from .profile import ScoringProfile
from .recommendations import rank_recommendations, synthesize_improvement_plan


def resolve_group_ids(profile: ScoringProfile, groups: Optional[Sequence[str]] = None) -> List[str]:
    """Return the groups to assess: all required groups by default, or those requested."""
    if not groups:
        return [group.group_id for group in profile.criteria.groups if not group.optional]
    known = {group.group_id for group in profile.criteria.groups}
    unknown = [group_id for group_id in groups if group_id not in known]
    if unknown:
        raise ValueError(
            f"Unknown group(s) {', '.join(unknown)} for profile '{profile.profile_id}'; "
            f"available: {', '.join(sorted(known))}."
        )
    # Remove duplicates while keeping the requested order.
    return list(dict.fromkeys(groups))


def load_criteria(
    profile: ScoringProfile,
    group_ids: Sequence[str],
    provider: Optional[Any] = None,
) -> List[Criterion]:
    """Load criteria for the groups using the injected or profile-configured provider."""
    active = provider or registry.create_criteria_provider(profile.criteria.provider)
    criteria = active.load(profile, group_ids)
    if not criteria:
        raise ValueError(
            f"No criteria were found in the knowledge graph for groups: {', '.join(group_ids)}."
        )
    return criteria


def assess(
    document: ParsedDocument,
    profile: ScoringProfile,
    *,
    groups: Optional[Sequence[str]] = None,
    criteria: Optional[Sequence[Criterion]] = None,
    provider: Optional[Any] = None,
    evaluator: Optional[Any] = None,
    synthesis_model: Optional[str] = None,
) -> AssessmentReport:
    """Assess ``document`` against ``profile`` and return the full report.

    ``criteria``, ``provider`` and ``evaluator`` can be injected, for example
    in tests or when the caller has already loaded the criteria.
    """
    group_ids = resolve_group_ids(profile, groups)
    if criteria is None:
        criteria = load_criteria(profile, group_ids, provider)
    criteria = [criterion for criterion in criteria if criterion.group_id in group_ids]

    active_evaluator = evaluator or registry.create_evaluator(profile.evaluator.type)
    evaluation = active_evaluator.evaluate(document, criteria, profile)
    results = tuple(
        apply_evidence_policy(document, result, profile.evidence_policy)
        for result in evaluation.results
    )

    group_scores = _group_scores(profile, group_ids, criteria, results)
    overall = _overall_score(profile, group_scores)
    recommendations = rank_recommendations(results, profile)

    usage = dict(evaluation.token_usage)
    plan = None
    if profile.recommendations.synthesize_plan and synthesis_model:
        plan, plan_usage = synthesize_improvement_plan(
            document.title, overall, group_scores, recommendations, model=synthesis_model
        )
        usage = merge_usage(usage, plan_usage)

    return AssessmentReport(
        document_id=document.document_id,
        title=document.title,
        profile_id=profile.profile_id,
        profile_hash=profile.profile_hash,
        graph_version=criteria_version(criteria),
        evaluator=profile.evaluator.type,
        model=evaluation.model,
        overall_score=overall,
        group_scores=group_scores,
        criterion_results=results,
        recommendations=recommendations,
        created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        token_usage=usage,
        improvement_plan=plan,
    )


def _aggregation_options(profile: ScoringProfile) -> Dict[str, Any]:
    return {**profile.aggregation.options, "scale": profile.aggregation.scale}


def _group_scores(
    profile: ScoringProfile,
    group_ids: Sequence[str],
    criteria: Sequence[Criterion],
    results: Sequence[CriterionResult],
) -> tuple:
    """Roll criterion levels up into one score per group (first aggregation level)."""
    aggregator = registry.create_aggregator(profile.aggregation.criterion_to_group)
    options = _aggregation_options(profile)
    weights = {criterion.criterion_id: criterion.weight for criterion in criteria}
    scale = profile.aggregation.scale

    scores = []
    for group_id in group_ids:
        group_results = [result for result in results if result.group_id == group_id]
        if not group_results:
            continue
        group = profile.criteria.group(group_id)
        value = aggregator.combine(
            [(result.level / result.max_level, weights.get(result.criterion_id, 1.0)) for result in group_results],
            options,
        )
        scores.append(
            GroupScore(
                group_id=group_id,
                name=group.name,
                kind=group.kind,
                score=round(value * scale, 1),
                level_label=profile.rubric.label_for(value * profile.rubric.max_level),
                weight=group.weight,
                criteria_count=len(group_results),
                included_in_overall=group.kind in profile.aggregation.include_kinds_in_overall,
            )
        )
    return tuple(scores)


def _overall_score(profile: ScoringProfile, group_scores: Sequence[GroupScore]) -> float:
    """Combine group scores into the overall score (second aggregation level)."""
    included = [group for group in group_scores if group.included_in_overall]
    # If only non-overall groups were requested (e.g. a perspective), score those.
    pool = included or list(group_scores)
    if not pool:
        return 0.0
    aggregator = registry.create_aggregator(profile.aggregation.group_to_overall)
    scale = profile.aggregation.scale
    value = aggregator.combine([(group.score / scale, group.weight) for group in pool], _aggregation_options(profile))
    return round(value * scale, 1)


__all__ = ["assess", "load_criteria", "resolve_group_ids"]
