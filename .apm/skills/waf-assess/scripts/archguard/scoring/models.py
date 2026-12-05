"""Data models shared by the criteria providers, evaluators, and scoring engine.

The models are deliberately generic: a ``Criterion`` can be a whole pillar
or a single WAF recommendation. ``subgroup`` optionally names the level in
between (for example the principle a recommendation belongs to). Scores roll
up from criteria to groups (pillars) to the overall score.
"""

import re
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Optional, Tuple


PRIORITY_VALUES = {"high": 3, "medium": 2, "low": 1}
_DIGITS = re.compile(r"(\d+)")


def natural_key(value: str) -> Tuple[Any, ...]:
    """Sort key that orders IDs like sec-6.8 before sec-6.10."""
    return tuple(int(part) if part.isdigit() else part for part in _DIGITS.split(value))


@dataclass(frozen=True)
class Criterion:
    """One assessable statement from the framework knowledge graph."""

    criterion_id: str
    group_id: str
    kind: str
    title: str
    text: str
    weight: float = 1.0
    source_refs: Tuple[str, ...] = ()
    metadata: Dict[str, Any] = field(default_factory=dict)
    subgroup: str = ""


@dataclass(frozen=True)
class Evidence:
    """A quote from the assessed document that supports a criterion level."""

    quote: str
    section_id: str
    verified: bool = False


@dataclass(frozen=True)
class Recommendation:
    """An improvement suggestion tied to a framework group and criterion."""

    group_id: str
    criterion_id: str
    title: str
    detail: str
    priority: str = "medium"
    rank_score: float = 0.0


@dataclass(frozen=True)
class CriterionResult:
    """The evaluated maturity level of the document for one criterion."""

    criterion_id: str
    group_id: str
    level: int
    max_level: int
    rationale: str
    evidence: Tuple[Evidence, ...] = ()
    gaps: Tuple[str, ...] = ()
    recommendations: Tuple[Recommendation, ...] = ()
    evidence_verified: bool = True
    evaluator: str = ""
    title: str = ""
    subgroup: str = ""


@dataclass(frozen=True)
class EvaluationOutput:
    """What an evaluator returns: results plus model/usage metadata."""

    results: Tuple[CriterionResult, ...]
    model: Optional[str] = None
    token_usage: Dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class GroupScore:
    """Aggregated score of one framework group (for example a pillar)."""

    group_id: str
    name: str
    kind: str
    score: float
    level_label: str
    weight: float
    criteria_count: int
    included_in_overall: bool


@dataclass(frozen=True)
class AssessmentReport:
    """Full result of assessing a document against a scoring profile."""

    document_id: str
    title: str
    profile_id: str
    profile_hash: str
    graph_version: str
    evaluator: str
    model: Optional[str]
    overall_score: float
    group_scores: Tuple[GroupScore, ...]
    criterion_results: Tuple[CriterionResult, ...]
    recommendations: Tuple[Recommendation, ...]
    created_at: str
    token_usage: Dict[str, int] = field(default_factory=dict)
    improvement_plan: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable representation of the report."""
        return asdict(self)


__all__ = [
    "AssessmentReport",
    "Criterion",
    "CriterionResult",
    "EvaluationOutput",
    "Evidence",
    "GroupScore",
    "PRIORITY_VALUES",
    "Recommendation",
    "natural_key",
]
