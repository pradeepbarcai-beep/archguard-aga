"""MCP-ready local functions for assessing architecture documents.

This module is the single contract used by the CLI, the MCP server
(``archguard.mcp_server``) and the skill scripts. To keep the MCP mapping
mechanical, every public function:

1. is a module-level function with full type hints and a docstring (these
   become the tool schema and description);
2. accepts and returns only JSON-native types (str, int, float, bool, list,
   dict, None);
3. passes handles (``document_id``) instead of large documents;
4. imports nothing from an agent framework or MCP library;
5. raises ``ValueError`` with an actionable message for invalid input.
"""

import logging
from dataclasses import asdict
from pathlib import Path
from threading import Lock
from typing import Any, Dict, List, Optional, Sequence, Tuple

from archguard.config.settings import get_assessment_settings, get_llm_settings
from ..graph.criteria import criteria_version
from ..guardrails import GuardrailPolicy, check_google_cloud_document, load_guardrails
from ..ingestion.html_document import load_html, parse_html
from ..scoring import engine, registry
from ..scoring.models import AssessmentReport, CriterionResult
from ..scoring.profile import ScoringProfile, load_profile
from .store import DocumentStore, ReportStore


logger = logging.getLogger(__name__)

# Module-level state; replaceable through ``configure`` (for tests or a persistent store).
_documents = DocumentStore()
_reports = ReportStore()
_providers: Dict[str, Any] = {}
_profile_directories: Optional[List[Path]] = None
_default_profile_path: Optional[Path] = None
_profile_cache: Dict[Path, Tuple[float, ScoringProfile]] = {}
_guardrails_path: Optional[Path] = None
_guardrails_cache: Dict[Path, Tuple[float, GuardrailPolicy]] = {}
_lock = Lock()
_MAX_GAPS_PER_GROUP = 10


# ---------------------------------------------------------------------------
# Public tool functions
# ---------------------------------------------------------------------------


def ingest_document(
    html: Optional[str] = None,
    path: Optional[str] = None,
    source: Optional[str] = None,
) -> Dict[str, Any]:
    """Parse an HTML architecture document and store it for assessment.

    Provide exactly one of ``html`` (the raw HTML content) or ``path`` (a file
    inside the configured document root, ARCHGUARD_DOCUMENT_ROOT). Only Google
    Cloud architectures are accepted: the document must name enough Google
    Cloud services (see config/guardrails.json), otherwise a ValueError
    explains what was detected.

    Args:
        html: Raw HTML content of the architecture document.
        path: Path of an .html file, relative to the document root or absolute
            inside it.
        source: Optional label for the document, such as the original file name.

    Returns:
        The document_id to use with the other tools, plus the title and an
        outline of the sections (id, title, level, character count).
    """
    if (html is None) == (path is None):
        raise ValueError("Provide exactly one of 'html' or 'path'.")
    if path is not None:
        html = load_html(Path(path))
        source = source or path
    document = parse_html(html, source=source)
    policy = guardrail_policy().document_policy
    if policy.require_google_cloud:
        check = check_google_cloud_document(document, policy)
        if not check.accepted:
            raise ValueError(check.reason)
    _documents.add(document)
    return document.to_dict()


def list_scoring_profiles() -> List[Dict[str, Any]]:
    """List the available scoring profiles.

    Returns:
        One entry per profile with its profile_id, description, evaluator,
        aggregation strategy, groups, and whether it is the default.
    """
    default_id = _default_profile().profile_id
    return [
        {**profile.summary(), "is_default": profile.profile_id == default_id}
        for profile in _all_profiles()
    ]


def list_criteria_groups(profile_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """List the framework groups (pillars and perspectives) a profile scores.

    Args:
        profile_id: Scoring profile to use; the default profile if omitted.

    Returns:
        One entry per group with group_id, name, kind (pillar or perspective),
        weight, whether it is optional, and whether it counts toward the
        overall score.
    """
    profile = _resolve_profile(profile_id)
    return [
        {
            "group_id": group.group_id,
            "name": group.name,
            "kind": group.kind,
            "weight": group.weight,
            "optional": group.optional,
            "included_in_overall": group.kind in profile.aggregation.include_kinds_in_overall,
        }
        for group in profile.criteria.groups
    ]


def get_criteria(group_id: str, profile_id: Optional[str] = None) -> Dict[str, Any]:
    """Return the knowledge-graph criteria used to assess one framework group.

    Args:
        group_id: Group (pillar or perspective) ID, for example "sec-5".
        profile_id: Scoring profile to use; the default profile if omitted.

    Returns:
        The group metadata and its criteria (criterion_id, title, framework
        text, weight, source references, and subgroup such as the principle).
    """
    profile = _resolve_profile(profile_id)
    group = profile.criteria.group(group_id)
    criteria = engine.load_criteria(profile, [group_id], _provider_for(profile))
    return {
        "group_id": group.group_id,
        "name": group.name,
        "kind": group.kind,
        "weight": group.weight,
        "graph_version": criteria_version(criteria),
        "criteria": [
            {
                "criterion_id": criterion.criterion_id,
                "title": criterion.title,
                "text": criterion.text,
                "weight": criterion.weight,
                "source_refs": list(criterion.source_refs),
                "subgroup": criterion.subgroup,
            }
            for criterion in criteria
        ],
    }


def score_document(
    document_id: str,
    groups: Optional[List[str]] = None,
    profile_id: Optional[str] = None,
    include_details: bool = False,
) -> Dict[str, Any]:
    """Score how well a document aligns with the Well-Architected Framework.

    Results are cached per document, profile, graph version, and group set,
    so repeated calls do not re-run the evaluation.

    Args:
        document_id: ID returned by ingest_document.
        groups: Optional list of group IDs to assess; by default all required
            pillars of the profile.
        profile_id: Scoring profile to use; the default profile if omitted.
        include_details: Also return per-criterion results with evidence.

    Returns:
        The overall score, per-group scores with gaps and either a rationale or,
        for checklist profiles, a per-principle summary (subgroups with
        evidenced/total items and score), ranked recommendations, and the
        profile, graph, and model versions used.
    """
    report = _get_or_run_report(document_id, groups, profile_id)
    scale = _resolve_profile(profile_id).aggregation.scale
    return _report_to_dict(report, include_details=include_details, scale=scale)


def assess_group(
    document_id: str,
    group_id: str,
    profile_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Return the detailed assessment of one framework group (pillar or perspective).

    Uses a cached full report when available; otherwise scores only this group.

    Args:
        document_id: ID returned by ingest_document.
        group_id: Group ID, for example "sec-6" for Reliability.
        profile_id: Scoring profile to use; the default profile if omitted.

    Returns:
        The group score and the group's recommendations, plus either the
        criterion results with verified evidence and gaps or, for checklist
        profiles (criteria grouped into subgroups such as principles), a compact
        view: subgroups with evidenced/total items and score, the evidenced
        items with their quote, and the items that are not evidenced.
    """
    profile = _resolve_profile(profile_id)
    profile.criteria.group(group_id)  # Validates the group ID early.
    _documents.require(document_id)
    report = _reports.find_with_group(document_id, profile.profile_hash, None, group_id)
    if report is None:
        report = _get_or_run_report(document_id, [group_id], profile.profile_id)

    group_score = next(group for group in report.group_scores if group.group_id == group_id)
    results = [result for result in report.criterion_results if result.group_id == group_id]
    data: Dict[str, Any] = {
        "document_id": document_id,
        "profile_id": report.profile_id,
        "graph_version": report.graph_version,
        "group": _plain(group_score),
    }
    if any(result.subgroup for result in results):
        # Checklist profiles have dozens of items per group; keep the agent context small.
        data["subgroups"] = _subgroup_summary(results, profile.aggregation.scale)
        data["evidenced"] = [
            {
                "criterion_id": result.criterion_id,
                "title": result.title,
                "subgroup": result.subgroup,
                "level": result.level,
                "quote": result.evidence[0].quote if result.evidence else "",
                "section_id": result.evidence[0].section_id if result.evidence else "",
            }
            for result in results
            if result.level > 0
        ]
        data["not_evidenced"] = [
            {"criterion_id": result.criterion_id, "title": result.title, "subgroup": result.subgroup}
            for result in results
            if result.level == 0
        ]
    else:
        data["criterion_results"] = [_criterion_to_dict(result) for result in results]
    data["recommendations"] = [_plain(item) for item in report.recommendations if item.group_id == group_id]
    return data


def suggest_improvements(
    document_id: str,
    group_id: Optional[str] = None,
    max_items: int = 10,
    profile_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Return ranked improvement suggestions for a document.

    Suggestions come from the cached assessment (it is computed first if
    needed) and are ordered by gap size, group weight, and priority.

    Args:
        document_id: ID returned by ingest_document.
        group_id: Optional group ID to limit the suggestions to one pillar.
        max_items: Maximum number of suggestions to return.
        profile_id: Scoring profile to use; the default profile if omitted.

    Returns:
        Suggestions with group_id, criterion_id, title, detail, priority, and
        rank_score. With checklist profiles the criterion_id is the framework
        recommendation ID (for example "sec-6.8.2.1").
    """
    if isinstance(max_items, bool) or not isinstance(max_items, int) or max_items < 1:
        raise ValueError("max_items must be a positive integer.")
    if group_id is not None:
        recommendations = assess_group(document_id, group_id, profile_id)["recommendations"]
    else:
        recommendations = [_plain(item) for item in _get_or_run_report(document_id, None, profile_id).recommendations]
    return recommendations[:max_items]


# ---------------------------------------------------------------------------
# Configuration (used by tests and future persistent backends)
# ---------------------------------------------------------------------------


def configure(
    *,
    profile_directories: Optional[Sequence[Path]] = None,
    default_profile_path: Optional[Path] = None,
    document_store: Optional[DocumentStore] = None,
    report_store: Optional[ReportStore] = None,
    providers: Optional[Dict[str, Any]] = None,
    guardrails_path: Optional[Path] = None,
) -> None:
    """Override the profile locations, stores, criteria providers, or guardrail policy."""
    global _documents, _reports, _profile_directories, _default_profile_path, _guardrails_path
    with _lock:
        if guardrails_path is not None:
            _guardrails_path = Path(guardrails_path).resolve()
        if profile_directories is not None:
            _profile_directories = [Path(directory).resolve() for directory in profile_directories]
        if default_profile_path is not None:
            _default_profile_path = Path(default_profile_path).resolve()
        if document_store is not None:
            _documents = document_store
        if report_store is not None:
            _reports = report_store
        if providers is not None:
            _providers.clear()
            _providers.update(providers)
        _profile_cache.clear()
        _guardrails_cache.clear()


def reset() -> None:
    """Restore the default configuration and clear all cached state."""
    global _documents, _reports, _profile_directories, _default_profile_path, _guardrails_path
    with _lock:
        _documents = DocumentStore()
        _reports = ReportStore()
        _providers.clear()
        _profile_directories = None
        _default_profile_path = None
        _guardrails_path = None
        _profile_cache.clear()
        _guardrails_cache.clear()


def guardrail_policy() -> GuardrailPolicy:
    """The guardrail policy (ARCHGUARD_GUARDRAILS), reloaded when the file changes."""
    path = (_guardrails_path or get_assessment_settings().guardrails).resolve()
    mtime = path.stat().st_mtime if path.exists() else 0.0
    cached = _guardrails_cache.get(path)
    if cached and cached[0] == mtime:
        return cached[1]
    policy = load_guardrails(path)
    _guardrails_cache[path] = (mtime, policy)
    return policy


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _get_or_run_report(
    document_id: str,
    groups: Optional[Sequence[str]],
    profile_id: Optional[str],
) -> AssessmentReport:
    document = _documents.require(document_id)
    profile = _resolve_profile(profile_id)
    group_ids = engine.resolve_group_ids(profile, groups)

    # Loading criteria is cheap and gives the graph version, so a fine-tuned
    # graph automatically invalidates cached reports.
    criteria = engine.load_criteria(profile, group_ids, _provider_for(profile))
    key = (document.document_id, profile.profile_hash, criteria_version(criteria), tuple(group_ids))
    cached = _reports.get(key)
    if cached is not None:
        return cached

    synthesis_model = None
    if profile.recommendations.synthesize_plan:
        synthesis_model = get_llm_settings().synthesis_model
    report = engine.assess(
        document, profile, groups=group_ids, criteria=criteria, synthesis_model=synthesis_model
    )
    _reports.put(key, report)
    return report


def _provider_for(profile: ScoringProfile) -> Any:
    """Reuse one provider per name (keeps Neo4j readiness checks to one per process)."""
    name = profile.criteria.provider
    with _lock:
        if name not in _providers:
            _providers[name] = registry.create_criteria_provider(name)
        return _providers[name]


def _profile_dirs() -> List[Path]:
    if _profile_directories is not None:
        return list(_profile_directories)
    return [_default_path().parent]


def _default_path() -> Path:
    return _default_profile_path or get_assessment_settings().scoring_profile


def _load_cached(path: Path) -> ScoringProfile:
    """Load a profile, reloading it when the file changes on disk."""
    mtime = path.stat().st_mtime
    cached = _profile_cache.get(path)
    if cached and cached[0] == mtime:
        return cached[1]
    profile = load_profile(path)
    _profile_cache[path] = (mtime, profile)
    return profile


def _all_profiles() -> List[ScoringProfile]:
    profiles: Dict[str, ScoringProfile] = {}
    for directory in _profile_dirs():
        for path in sorted(directory.glob("*.json")):
            try:
                profile = _load_cached(path.resolve())
            except ValueError as error:
                # One broken profile must not hide the others.
                logger.warning("Skipping invalid scoring profile %s: %s", path, error)
                continue
            profiles.setdefault(profile.profile_id, profile)
    return list(profiles.values())


def _default_profile() -> ScoringProfile:
    return _load_cached(_default_path().resolve())


def _resolve_profile(profile_id: Optional[str]) -> ScoringProfile:
    if not profile_id:
        return _default_profile()
    for profile in _all_profiles():
        if profile.profile_id == profile_id:
            return profile
    available = ", ".join(sorted(profile.profile_id for profile in _all_profiles()))
    raise ValueError(f"Unknown profile_id '{profile_id}'; available: {available}.")


def _plain(item: Any) -> Dict[str, Any]:
    return asdict(item)


def _criterion_to_dict(result: CriterionResult) -> Dict[str, Any]:
    data = _plain(result)
    # Recommendations are reported once, at report or group level.
    data.pop("recommendations", None)
    return data


def _subgroup_summary(results: Sequence[CriterionResult], scale: float) -> List[Dict[str, Any]]:
    """Per-subgroup (for example per-principle) counts and score, in first-seen order."""
    subgroups: Dict[str, List[CriterionResult]] = {}
    for result in results:
        subgroups.setdefault(result.subgroup, []).append(result)
    return [
        {
            "name": name,
            "evidenced": sum(1 for result in items if result.level > 0),
            "total": len(items),
            "score": round(sum(result.level / result.max_level for result in items) / len(items) * scale, 1),
        }
        for name, items in subgroups.items()
    ]


def _report_to_dict(report: AssessmentReport, *, include_details: bool, scale: float = 100.0) -> Dict[str, Any]:
    """Compact report: enough for the agent to explain, without bloating its context."""
    by_group: Dict[str, List[CriterionResult]] = {}
    for result in report.criterion_results:
        by_group.setdefault(result.group_id, []).append(result)

    groups = []
    for group in report.group_scores:
        results = by_group.get(group.group_id, [])
        entry: Dict[str, Any] = {
            **_plain(group),
            "gaps": list(dict.fromkeys(gap for result in results for gap in result.gaps))[:_MAX_GAPS_PER_GROUP],
            "evidence_count": sum(len(result.evidence) for result in results),
        }
        if any(result.subgroup for result in results):
            entry["subgroups"] = _subgroup_summary(results, scale)
        else:
            entry["rationale"] = " ".join(result.rationale for result in results if result.rationale)
        groups.append(entry)

    data: Dict[str, Any] = {
        "document_id": report.document_id,
        "title": report.title,
        "profile_id": report.profile_id,
        "profile_hash": report.profile_hash,
        "graph_version": report.graph_version,
        "evaluator": report.evaluator,
        "model": report.model,
        "overall_score": report.overall_score,
        "group_scores": groups,
        "recommendations": [_plain(item) for item in report.recommendations],
        "improvement_plan": report.improvement_plan,
        "token_usage": dict(report.token_usage),
        "created_at": report.created_at,
    }
    if include_details:
        data["criterion_results"] = [_criterion_to_dict(result) for result in report.criterion_results]
    return data


# The public tool surface, in the order an agent typically uses it.
TOOL_FUNCTIONS = (
    ingest_document,
    list_scoring_profiles,
    list_criteria_groups,
    get_criteria,
    score_document,
    assess_group,
    suggest_improvements,
)

__all__ = [
    "TOOL_FUNCTIONS",
    "assess_group",
    "configure",
    "get_criteria",
    "guardrail_policy",
    "ingest_document",
    "list_criteria_groups",
    "list_scoring_profiles",
    "reset",
    "score_document",
    "suggest_improvements",
]
