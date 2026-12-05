"""Rank and deduplicate improvement suggestions, and optionally synthesise a plan."""

from dataclasses import replace
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from . import gemini_client
from .evidence import normalize_for_match
from .llm_schemas import ImprovementPlanOut
from .models import PRIORITY_VALUES, CriterionResult, GroupScore, Recommendation, natural_key
from .profile import ScoringProfile


def rank_recommendations(
    results: Sequence[CriterionResult],
    profile: ScoringProfile,
) -> Tuple[Recommendation, ...]:
    """Order suggestions by ``gap x group weight x priority`` and apply the limits.

    The gap is how far the criterion is from the top rubric level, so
    suggestions for weak, heavily weighted pillars come first.
    """
    best: Dict[str, Recommendation] = {}
    for result in results:
        gap = (result.max_level - result.level) / result.max_level if result.max_level else 0.0
        weight = profile.criteria.group(result.group_id).weight
        for recommendation in result.recommendations:
            score = round(gap * weight * PRIORITY_VALUES.get(recommendation.priority, 2), 4)
            ranked = replace(recommendation, rank_score=score)
            # Deduplicate by normalized title, keeping the highest-ranked copy.
            key = normalize_for_match(recommendation.title)
            if key not in best or best[key].rank_score < score:
                best[key] = ranked

    group_order = {group.group_id: index for index, group in enumerate(profile.criteria.groups)}
    ordered = sorted(
        best.values(),
        # Ties keep framework (ToC) order, then title order.
        key=lambda item: (-item.rank_score, group_order.get(item.group_id, 0), natural_key(item.criterion_id), item.title),
    )

    limits = profile.recommendations
    per_group: Dict[str, int] = {}
    selected: List[Recommendation] = []
    for recommendation in ordered:
        if per_group.get(recommendation.group_id, 0) >= limits.max_per_group:
            continue
        per_group[recommendation.group_id] = per_group.get(recommendation.group_id, 0) + 1
        selected.append(recommendation)
        if len(selected) >= limits.max_total:
            break
    return tuple(selected)


def synthesize_improvement_plan(
    title: str,
    overall_score: float,
    group_scores: Sequence[GroupScore],
    recommendations: Sequence[Recommendation],
    *,
    model: str,
    generate: Optional[Callable[..., Tuple[ImprovementPlanOut, Dict[str, int]]]] = None,
) -> Tuple[str, Dict[str, int]]:
    """Turn the ranked suggestions into a short, ordered improvement plan.

    This is the only call that may use a larger (Pro) model. It gets only the
    compact scores and suggestions, never the full document.
    """
    lines = [f"Document: {title}", f"Overall alignment score: {overall_score}"]
    lines += [f"- {group.name}: {group.score} ({group.level_label})" for group in group_scores]
    lines.append("Ranked recommendations:")
    lines += [f"- [{item.priority}] {item.title}: {item.detail}" for item in recommendations]
    prompt = (
        "Write a prioritised improvement plan for this architecture based on the "
        "Google Cloud Well-Architected Framework assessment below.\n\n" + "\n".join(lines)
    )
    plan, usage = (generate or gemini_client.generate_structured)(
        prompt, ImprovementPlanOut, model=model, temperature=0.2
    )
    steps = "\n".join(f"{index}. {step}" for index, step in enumerate(plan.steps, start=1))
    return f"{plan.summary}\n\n{steps}".strip(), usage


__all__ = ["rank_recommendations", "synthesize_improvement_plan"]
