"""Guardrail policy: the agent's topic scope and the Google Cloud document check.

The policy lives in ``archguard/config/guardrails.json``
(``ARCHGUARD_GUARDRAILS``). The document check is deterministic (no LLM) so
it applies at every entry point that ingests a document. The topic scope is
enforced by the agent harness through the waf-assessor agent and the skill
instructions; ``ScopeDecisionOut`` supports an LLM topic classifier.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence, Tuple

from .ingestion.html_document import ParsedDocument
from .scoring.evidence import normalize_for_match


@dataclass(frozen=True)
class TopicGuardPolicy:
    """What the agent may talk about and how it refuses everything else."""

    enabled: bool
    scope: str
    refusal: str
    model: Optional[str] = None
    # None keeps the model's default; 0 disables thinking where the model supports it.
    thinking_budget: Optional[int] = None
    timeout_seconds: float = 15.0


@dataclass(frozen=True)
class DocumentPolicy:
    """Which documents may be assessed."""

    require_google_cloud: bool
    min_google_cloud_mentions: int
    google_cloud_markers: Tuple[str, ...]
    other_cloud_markers: Tuple[str, ...]


@dataclass(frozen=True)
class GuardrailPolicy:
    topic_guard: TopicGuardPolicy
    document_policy: DocumentPolicy


@dataclass(frozen=True)
class CloudCheck:
    """Result of the Google Cloud document check."""

    google_cloud_mentions: Tuple[str, ...]
    other_cloud_mentions: Tuple[str, ...]
    accepted: bool
    reason: str


def load_guardrails(path: Path) -> GuardrailPolicy:
    """Read and validate a guardrail policy file."""
    path = Path(path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"Could not read the guardrail policy {path}: {error}") from error
    return parse_guardrails(raw, str(path))


def parse_guardrails(raw: Any, context: str = "guardrail policy") -> GuardrailPolicy:
    """Validate a guardrail policy mapping."""
    if not isinstance(raw, Mapping):
        raise ValueError(f"{context} must contain a JSON object.")
    topic = _mapping(raw, "topic_guard", context)
    documents = _mapping(raw, "document_policy", context)
    model = topic.get("model")
    if model is not None and (not isinstance(model, str) or not model.strip()):
        raise ValueError(f"{context}.topic_guard.model must be null or a model name.")
    timeout = topic.get("timeout_seconds", 15.0)
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 0 < timeout < float("inf"):
        raise ValueError(f"{context}.topic_guard.timeout_seconds must be a positive number.")
    budget = topic.get("thinking_budget")
    if budget is not None and (isinstance(budget, bool) or not isinstance(budget, int) or budget < 0):
        raise ValueError(f"{context}.topic_guard.thinking_budget must be null or a non-negative integer.")
    minimum = documents.get("min_google_cloud_mentions", 2)
    if isinstance(minimum, bool) or not isinstance(minimum, int) or minimum < 1:
        raise ValueError(f"{context}.document_policy.min_google_cloud_mentions must be a positive integer.")
    return GuardrailPolicy(
        topic_guard=TopicGuardPolicy(
            enabled=bool(topic.get("enabled", True)),
            scope=_text(topic, "scope", f"{context}.topic_guard"),
            refusal=_text(topic, "refusal", f"{context}.topic_guard"),
            model=model.strip() if model else None,
            thinking_budget=budget,
            timeout_seconds=float(timeout),
        ),
        document_policy=DocumentPolicy(
            require_google_cloud=bool(documents.get("require_google_cloud", True)),
            min_google_cloud_mentions=minimum,
            google_cloud_markers=_markers(documents, "google_cloud_markers", f"{context}.document_policy"),
            other_cloud_markers=_markers(documents, "other_cloud_markers", f"{context}.document_policy"),
        ),
    )


def check_google_cloud_document(document: ParsedDocument, policy: DocumentPolicy) -> CloudCheck:
    """Decide whether a document is a Google Cloud architecture.

    Distinct markers are matched as whole words on the normalized text. The
    document is accepted when it names at least ``min_google_cloud_mentions``
    Google Cloud markers and no more other-cloud markers than Google Cloud ones.
    """
    haystack = f" {normalize_for_match(f'{document.title} {document.full_text}')} "
    google_cloud = _found(haystack, policy.google_cloud_markers)
    other_cloud = _found(haystack, policy.other_cloud_markers)
    accepted = len(google_cloud) >= policy.min_google_cloud_mentions and len(google_cloud) >= len(other_cloud)
    google = f"{len(google_cloud)} Google Cloud term(s) ({_list(google_cloud)})" if google_cloud else "no Google Cloud terms"
    if accepted:
        reason = f"The document names {google}."
    else:
        other = f" and other-cloud terms ({_list(other_cloud)})" if other_cloud else ""
        reason = (
            f"Only Google Cloud architectures can be assessed. This document names {google}{other}. "
            f"At least {policy.min_google_cloud_mentions} Google Cloud services are needed, and they "
            "must outnumber other-cloud terms."
        )
    return CloudCheck(google_cloud, other_cloud, accepted, reason)


def _found(haystack: str, markers: Sequence[str]) -> Tuple[str, ...]:
    return tuple(marker for marker in markers if f" {normalize_for_match(marker)} " in haystack)


def _list(values: Sequence[str]) -> str:
    return ", ".join(values)


def _mapping(raw: Mapping[str, Any], key: str, context: str) -> Mapping[str, Any]:
    value = raw.get(key)
    if not isinstance(value, Mapping):
        raise ValueError(f"{context}.{key} must be an object.")
    return value


def _text(raw: Mapping[str, Any], key: str, context: str) -> str:
    value = raw.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{context}.{key} must be a non-empty string.")
    return value.strip()


def _markers(raw: Mapping[str, Any], key: str, context: str) -> Tuple[str, ...]:
    value = raw.get(key)
    if not isinstance(value, list) or not value or not all(
        isinstance(item, str) and normalize_for_match(item) for item in value
    ):
        raise ValueError(f"{context}.{key} must be a non-empty list of names.")
    return tuple(item.strip() for item in value)


__all__ = [
    "CloudCheck",
    "DocumentPolicy",
    "GuardrailPolicy",
    "TopicGuardPolicy",
    "check_google_cloud_document",
    "load_guardrails",
    "parse_guardrails",
]
