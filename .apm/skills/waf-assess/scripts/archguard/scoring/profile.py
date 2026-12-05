"""Load and validate versioned scoring profiles from JSON.

A scoring profile holds everything that may change as the knowledge graph
is fine-tuned: which criteria to load, the rubric, the evaluator strategy,
the evidence policy, the aggregation strategy and weights, and the
recommendation ranking. Changing any of these is a config change, not a
code change.

A profile may set ``"extends": "<other profile file>"`` to inherit another
profile and override only selected keys (deep merge).
"""

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Set, Tuple


_ALLOWED_BATCH_MODES = {"per_criterion", "per_group", "single_call"}
_ALLOWED_RANKING = {"gap_x_weight"}


@dataclass(frozen=True)
class GroupConfig:
    """A framework group (pillar or perspective) and how it is scored."""

    group_id: str
    name: str
    kind: str
    weight: float = 1.0
    optional: bool = False
    keywords: Tuple[str, ...] = ()


@dataclass(frozen=True)
class CriteriaConfig:
    """Which criteria provider to use and how to query it."""

    provider: str
    groups: Tuple[GroupConfig, ...]
    query: Optional[str] = None
    options: Dict[str, Any] = field(default_factory=dict)

    def group(self, group_id: str) -> GroupConfig:
        for group in self.groups:
            if group.group_id == group_id:
                return group
        raise ValueError(f"Unknown criteria group '{group_id}'.")


@dataclass(frozen=True)
class RubricLevel:
    value: int
    label: str
    description: str


@dataclass(frozen=True)
class Rubric:
    levels: Tuple[RubricLevel, ...]

    @property
    def max_level(self) -> int:
        return self.levels[-1].value

    def label_for(self, level: float) -> str:
        """Return the label of the rubric level nearest to ``level``."""
        nearest = min(self.levels, key=lambda item: abs(item.value - level))
        return nearest.label


@dataclass(frozen=True)
class EvaluatorConfig:
    type: str
    batch: str = "per_group"
    temperature: float = 0.0
    use_context_cache: bool = True
    model: Optional[str] = None
    options: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class EvidencePolicy:
    require_verbatim_quote: bool = True
    cap_level_without_evidence: int = 1


@dataclass(frozen=True)
class AggregationConfig:
    criterion_to_group: str = "weighted_mean"
    group_to_overall: str = "weighted_mean"
    scale: float = 100.0
    include_kinds_in_overall: Tuple[str, ...] = ("pillar",)
    options: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class RecommendationConfig:
    max_per_group: int = 3
    max_total: int = 10
    rank_by: str = "gap_x_weight"
    synthesize_plan: bool = False


@dataclass(frozen=True)
class ScoringProfile:
    """A fully validated scoring profile."""

    profile_id: str
    description: str
    criteria: CriteriaConfig
    rubric: Rubric
    evaluator: EvaluatorConfig
    evidence_policy: EvidencePolicy
    aggregation: AggregationConfig
    recommendations: RecommendationConfig
    profile_hash: str
    source_path: Optional[str] = None

    def summary(self) -> Dict[str, Any]:
        """Return a small JSON-serializable description of the profile."""
        return {
            "profile_id": self.profile_id,
            "description": self.description,
            "profile_hash": self.profile_hash,
            "criteria_provider": self.criteria.provider,
            "evaluator": self.evaluator.type,
            "aggregation": self.aggregation.group_to_overall,
            "groups": [group.group_id for group in self.criteria.groups],
        }


def load_profile(path: Path) -> ScoringProfile:
    """Read, merge (``extends``), and validate a scoring profile JSON file."""
    path = Path(path).resolve()
    raw = _read_with_extends(path, seen=set())
    return parse_profile(raw, source_path=str(path))


def parse_profile(raw: Mapping[str, Any], source_path: Optional[str] = None) -> ScoringProfile:
    """Validate a profile mapping and build the typed ``ScoringProfile``."""
    context = source_path or "scoring profile"
    if not isinstance(raw, Mapping):
        raise ValueError(f"{context} must contain a JSON object.")

    profile_id = _required_str(raw, "profile_id", context)
    criteria = _parse_criteria(_required_mapping(raw, "criteria", context), context)
    rubric = _parse_rubric(_required_mapping(raw, "rubric", context), context)
    evaluator = _parse_evaluator(_required_mapping(raw, "evaluator", context), context)
    evidence_policy = _parse_evidence_policy(raw.get("evidence_policy", {}), rubric, context)
    aggregation = _parse_aggregation(raw.get("aggregation", {}), context)
    recommendations = _parse_recommendations(raw.get("recommendations", {}), context)

    # The hash identifies the effective configuration; it is stored in every
    # report and used as part of the result cache key.
    canonical = json.dumps(raw, sort_keys=True, separators=(",", ":"))
    profile_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:12]

    profile = ScoringProfile(
        profile_id=profile_id,
        description=str(raw.get("description", "")),
        criteria=criteria,
        rubric=rubric,
        evaluator=evaluator,
        evidence_policy=evidence_policy,
        aggregation=aggregation,
        recommendations=recommendations,
        profile_hash=profile_hash,
        source_path=source_path,
    )
    _validate_strategy_names(profile, context)
    return profile


def _read_with_extends(path: Path, seen: Set[Path]) -> Dict[str, Any]:
    if path in seen:
        raise ValueError(f"Scoring profile {path} has a circular 'extends' chain.")
    seen.add(path)
    try:
        with path.open(encoding="utf-8") as profile_file:
            raw = json.load(profile_file)
    except FileNotFoundError as error:
        raise ValueError(f"Scoring profile {path} does not exist.") from error
    except json.JSONDecodeError as error:
        raise ValueError(
            f"Invalid scoring profile JSON in {path} at line {error.lineno}, "
            f"column {error.colno}: {error.msg}"
        ) from error
    if not isinstance(raw, dict):
        raise ValueError(f"Scoring profile {path} must contain a JSON object.")

    parent_name = raw.pop("extends", None)
    if parent_name is None:
        return raw
    parent = _read_with_extends((path.parent / parent_name).resolve(), seen)
    return _deep_merge(parent, raw)


def _deep_merge(base: Dict[str, Any], override: Mapping[str, Any]) -> Dict[str, Any]:
    """Merge ``override`` into ``base``; nested objects merge, other values replace."""
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, Mapping) and isinstance(merged.get(key), Mapping):
            merged[key] = _deep_merge(dict(merged[key]), value)
        else:
            merged[key] = value
    return merged


def _parse_criteria(raw: Mapping[str, Any], context: str) -> CriteriaConfig:
    groups_raw = _required_mapping(raw, "groups", f"{context}.criteria")
    if not groups_raw:
        raise ValueError(f"{context}.criteria.groups must define at least one group.")

    groups: List[GroupConfig] = []
    for group_id, group_raw in groups_raw.items():
        group_context = f"{context}.criteria.groups.{group_id}"
        if not isinstance(group_raw, Mapping):
            raise ValueError(f"{group_context} must be an object.")
        keywords = group_raw.get("keywords", [])
        if not isinstance(keywords, list) or not all(isinstance(k, str) for k in keywords):
            raise ValueError(f"{group_context}.keywords must be a list of strings.")
        groups.append(
            GroupConfig(
                group_id=str(group_id),
                name=_required_str(group_raw, "name", group_context),
                kind=_required_str(group_raw, "kind", group_context),
                weight=_non_negative(group_raw.get("weight", 1.0), f"{group_context}.weight"),
                optional=bool(group_raw.get("optional", False)),
                keywords=tuple(k.strip() for k in keywords if k.strip()),
            )
        )

    options = raw.get("options", {})
    if not isinstance(options, Mapping):
        raise ValueError(f"{context}.criteria.options must be an object.")
    query = raw.get("query")
    if query is not None and (not isinstance(query, str) or not query.strip()):
        raise ValueError(f"{context}.criteria.query must be a non-empty string.")
    return CriteriaConfig(
        provider=_required_str(raw, "provider", f"{context}.criteria"),
        groups=tuple(groups),
        query=query,
        options=dict(options),
    )


def _parse_rubric(raw: Mapping[str, Any], context: str) -> Rubric:
    levels_raw = raw.get("levels")
    if not isinstance(levels_raw, list) or len(levels_raw) < 2:
        raise ValueError(f"{context}.rubric.levels must list at least two levels.")
    levels = []
    for index, level_raw in enumerate(levels_raw):
        level_context = f"{context}.rubric.levels[{index}]"
        if not isinstance(level_raw, Mapping):
            raise ValueError(f"{level_context} must be an object.")
        value = level_raw.get("value")
        # Levels must be 0, 1, 2, ... so that level / max_level is meaningful.
        if isinstance(value, bool) or value != index:
            raise ValueError(f"{level_context}.value must be {index} (levels start at 0 and are contiguous).")
        levels.append(
            RubricLevel(
                value=index,
                label=_required_str(level_raw, "label", level_context),
                description=str(level_raw.get("description", "")),
            )
        )
    return Rubric(levels=tuple(levels))


def _parse_evaluator(raw: Mapping[str, Any], context: str) -> EvaluatorConfig:
    batch = raw.get("batch", "per_group")
    if batch not in _ALLOWED_BATCH_MODES:
        raise ValueError(
            f"{context}.evaluator.batch must be one of: {', '.join(sorted(_ALLOWED_BATCH_MODES))}."
        )
    temperature = raw.get("temperature", 0.0)
    if isinstance(temperature, bool) or not isinstance(temperature, (int, float)) or not 0 <= temperature <= 2:
        raise ValueError(f"{context}.evaluator.temperature must be between 0 and 2.")
    options = raw.get("options", {})
    if not isinstance(options, Mapping):
        raise ValueError(f"{context}.evaluator.options must be an object.")
    return EvaluatorConfig(
        type=_required_str(raw, "type", f"{context}.evaluator"),
        batch=batch,
        temperature=float(temperature),
        use_context_cache=bool(raw.get("use_context_cache", True)),
        model=raw.get("model") or None,
        options=dict(options),
    )


def _parse_evidence_policy(raw: Any, rubric: Rubric, context: str) -> EvidencePolicy:
    if not isinstance(raw, Mapping):
        raise ValueError(f"{context}.evidence_policy must be an object.")
    cap = raw.get("cap_level_without_evidence", 1)
    if isinstance(cap, bool) or not isinstance(cap, int) or not 0 <= cap <= rubric.max_level:
        raise ValueError(
            f"{context}.evidence_policy.cap_level_without_evidence must be between 0 and {rubric.max_level}."
        )
    return EvidencePolicy(
        require_verbatim_quote=bool(raw.get("require_verbatim_quote", True)),
        cap_level_without_evidence=cap,
    )


def _parse_aggregation(raw: Any, context: str) -> AggregationConfig:
    if not isinstance(raw, Mapping):
        raise ValueError(f"{context}.aggregation must be an object.")
    kinds = raw.get("include_kinds_in_overall", ["pillar"])
    if not isinstance(kinds, list) or not kinds or not all(isinstance(k, str) for k in kinds):
        raise ValueError(f"{context}.aggregation.include_kinds_in_overall must be a non-empty list of strings.")
    scale = raw.get("scale", 100)
    if isinstance(scale, bool) or not isinstance(scale, (int, float)) or scale <= 0:
        raise ValueError(f"{context}.aggregation.scale must be a positive number.")
    options = raw.get("options", {})
    if not isinstance(options, Mapping):
        raise ValueError(f"{context}.aggregation.options must be an object.")
    return AggregationConfig(
        criterion_to_group=str(raw.get("criterion_to_group", "weighted_mean")),
        group_to_overall=str(raw.get("group_to_overall", "weighted_mean")),
        scale=float(scale),
        include_kinds_in_overall=tuple(kinds),
        options=dict(options),
    )


def _parse_recommendations(raw: Any, context: str) -> RecommendationConfig:
    if not isinstance(raw, Mapping):
        raise ValueError(f"{context}.recommendations must be an object.")
    rank_by = raw.get("rank_by", "gap_x_weight")
    if rank_by not in _ALLOWED_RANKING:
        raise ValueError(f"{context}.recommendations.rank_by must be one of: {', '.join(sorted(_ALLOWED_RANKING))}.")
    limits = {}
    for key, default in (("max_per_group", 3), ("max_total", 10)):
        value = raw.get(key, default)
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"{context}.recommendations.{key} must be a positive integer.")
        limits[key] = value
    return RecommendationConfig(
        rank_by=rank_by,
        synthesize_plan=bool(raw.get("synthesize_plan", False)),
        **limits,
    )


def _validate_strategy_names(profile: ScoringProfile, context: str) -> None:
    # Imported here to avoid a circular import (the registry imports the
    # strategy modules, which import this module).
    from .registry import AGGREGATORS, CRITERIA_PROVIDERS, EVALUATORS

    checks = (
        ("criteria.provider", profile.criteria.provider, CRITERIA_PROVIDERS),
        ("evaluator.type", profile.evaluator.type, EVALUATORS),
        ("aggregation.criterion_to_group", profile.aggregation.criterion_to_group, AGGREGATORS),
        ("aggregation.group_to_overall", profile.aggregation.group_to_overall, AGGREGATORS),
    )
    for key, name, registry in checks:
        if name not in registry:
            raise ValueError(
                f"{context}.{key} '{name}' is not registered; available: {', '.join(sorted(registry))}."
            )


def _required_mapping(raw: Mapping[str, Any], key: str, context: str) -> Mapping[str, Any]:
    value = raw.get(key)
    if not isinstance(value, Mapping):
        raise ValueError(f"{context}.{key} must be an object.")
    return value


def _required_str(raw: Mapping[str, Any], key: str, context: str) -> str:
    value = raw.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{context}.{key} must be a non-empty string.")
    return value.strip()


def _non_negative(value: Any, context: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise ValueError(f"{context} must be a non-negative number.")
    return float(value)


__all__ = [
    "AggregationConfig",
    "CriteriaConfig",
    "EvaluatorConfig",
    "EvidencePolicy",
    "GroupConfig",
    "RecommendationConfig",
    "Rubric",
    "RubricLevel",
    "ScoringProfile",
    "load_profile",
    "parse_profile",
]
