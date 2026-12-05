"""Verify evidence quotes against the document and apply the evidence policy.

This runs without an LLM so that unsupported (hallucinated) evidence cannot
inflate a score.
"""

import re
from dataclasses import replace

from ..ingestion.html_document import ParsedDocument
from .models import CriterionResult, Evidence
from .profile import EvidencePolicy


_NON_WORD = re.compile(r"[\W_]+", re.UNICODE)
# Quotes shorter than this are too generic to count as evidence.
_MIN_QUOTE_CHARS = 12


def normalize_for_match(text: str) -> str:
    """Lowercase and collapse punctuation/whitespace so quotes match robustly."""
    return _NON_WORD.sub(" ", text.lower()).strip()


def quote_in_document(document: ParsedDocument, quote: str) -> bool:
    """True if ``quote`` appears verbatim (after normalisation) in the document and is long enough to count."""
    needle = normalize_for_match(quote)
    return len(needle) >= _MIN_QUOTE_CHARS and needle in normalize_for_match(document.full_text)


def apply_evidence_policy(
    document: ParsedDocument,
    result: CriterionResult,
    policy: EvidencePolicy,
) -> CriterionResult:
    """Mark each quote as verified or not, drop unverified ones, and cap the level.

    If verbatim quotes are required and no verified quote remains, the level
    is capped at ``policy.cap_level_without_evidence``.
    """
    haystack = normalize_for_match(document.full_text)
    section_ids = {section.section_id for section in document.sections}

    verified = []
    for evidence in result.evidence:
        needle = normalize_for_match(evidence.quote)
        if len(needle) >= _MIN_QUOTE_CHARS and needle in haystack:
            # Unknown section IDs are kept but blanked rather than trusted.
            section_id = evidence.section_id if evidence.section_id in section_ids else ""
            verified.append(Evidence(quote=evidence.quote.strip(), section_id=section_id, verified=True))

    level = result.level
    has_evidence = bool(verified)
    if policy.require_verbatim_quote and not has_evidence:
        level = min(level, policy.cap_level_without_evidence)

    return replace(
        result,
        level=level,
        evidence=tuple(verified),
        evidence_verified=has_evidence or level == 0,
    )


__all__ = ["apply_evidence_policy", "normalize_for_match", "quote_in_document"]
