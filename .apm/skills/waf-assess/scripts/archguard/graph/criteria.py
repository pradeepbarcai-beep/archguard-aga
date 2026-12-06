"""Load assessment criteria from the Well-Architected Framework knowledge graph.

Criteria providers turn graph content into generic ``Criterion`` records.
Which provider runs, which Cypher query it executes, and how criteria are
grouped all come from the scoring profile. Fine-tuning the graph therefore
only needs a new or updated profile, not code changes.
"""

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Protocol, Sequence

from neo4j import Driver

from archguard.config.settings import settings, workspace_path
from .client import ensure_ready, get_driver
from ..scoring.models import Criterion, natural_key
from ..scoring.profile import ScoringProfile


class CriteriaProvider(Protocol):
    """Interface every criteria provider implements."""

    def load(self, profile: ScoringProfile, group_ids: Sequence[str]) -> List[Criterion]:
        """Return the criteria for the requested groups."""


def criteria_version(criteria: Iterable[Criterion]) -> str:
    """Hash criterion IDs and texts; changes whenever the graph content changes."""
    digest = hashlib.sha256()
    for criterion in sorted(criteria, key=lambda item: item.criterion_id):
        digest.update(f"{criterion.criterion_id}\x1f{criterion.title}\x1f{criterion.text}\x1e".encode("utf-8"))
    return digest.hexdigest()[:12]


class Neo4jCypherCriteriaProvider:
    """Run the profile's Cypher query and map each row to a ``Criterion``.

    The query receives ``$group_ids`` and must return ``criterion_id``,
    ``group_id`` and ``title``. Optional columns: ``text``, ``kind``,
    ``weight``, ``source_refs`` (list), ``related`` (list of related entity
    names) and ``subgroup`` (for example the principle name). If ``options.enrich_from_processed_json`` is set, the section
    summaries and key statements from that file are appended to the criterion
    text, because the current graph stores them only in the JSON.
    """

    def __init__(self, driver: Optional[Driver] = None) -> None:
        self._driver = driver
        self._ready = driver is not None

    def load(self, profile: ScoringProfile, group_ids: Sequence[str]) -> List[Criterion]:
        query = profile.criteria.query
        if not query:
            raise ValueError("The neo4j_cypher criteria provider requires criteria.query in the profile.")

        driver = self._active_driver()
        with driver.session(database=settings.neo4j_database) as session:
            rows = session.execute_read(
                lambda transaction: [
                    record.data() for record in transaction.run(query, group_ids=list(group_ids))
                ]
            )

        enrichment = _load_enrichment(profile.criteria.options.get("enrich_from_processed_json"))
        criteria = [_row_to_criterion(row, profile, enrichment) for row in rows]
        return _ordered(criteria, group_ids)

    def _active_driver(self) -> Driver:
        # Start or verify the local Neo4j container once, on first use only.
        if not self._ready:
            ensure_ready()
            self._ready = True
        return self._driver or get_driver()


class ProcessedJsonCriteriaProvider:
    """Read criteria straight from a processed graph JSON file (no Neo4j).

    Useful for offline runs and tests. Each requested group becomes one
    criterion built from the matching ``sections[]`` entry, using the same
    shape as ``Neo4jCypherCriteriaProvider`` with enrichment enabled.
    """

    def load(self, profile: ScoringProfile, group_ids: Sequence[str]) -> List[Criterion]:
        path = profile.criteria.options.get("processed_json") or profile.criteria.options.get(
            "enrich_from_processed_json"
        )
        if not path:
            raise ValueError(
                "The processed_json criteria provider requires criteria.options.processed_json."
            )
        enrichment = _load_enrichment(path)
        criteria = []
        for group_id in group_ids:
            section = enrichment.get(group_id)
            if section is None:
                continue
            row = {
                "criterion_id": group_id,
                "group_id": group_id,
                "title": section["title"],
                "source_refs": [group_id],
            }
            criteria.append(_row_to_criterion(row, profile, enrichment))
        return _ordered(criteria, group_ids)


class KuzuCriteriaProvider:
    """Run criteria queries against the embedded Kùzu database."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self._db_path = db_path

    def load(self, profile: ScoringProfile, group_ids: Sequence[str]) -> List[Criterion]:
        from .kuzu_provider import ensure_kuzu_database, load_kuzu_checklist_rows, load_kuzu_pillar_rows

        ensure_kuzu_database(self._db_path)
        query = profile.criteria.query or ""
        query_type = profile.criteria.options.get("query_type")
        if not query_type:
            if "Recommendation" in query and "subgroup" in query:
                query_type = "checklist"
            else:
                query_type = "pillar"

        if query_type == "checklist":
            rows = load_kuzu_checklist_rows(group_ids)
        else:
            rows = load_kuzu_pillar_rows(group_ids)

        enrichment = _load_enrichment(profile.criteria.options.get("enrich_from_processed_json"))
        criteria = [_row_to_criterion(row, profile, enrichment) for row in rows]
        return _ordered(criteria, group_ids)


def _row_to_criterion(
    row: Mapping[str, Any],
    profile: ScoringProfile,
    enrichment: Mapping[str, Mapping[str, Any]],
) -> Criterion:
    criterion_id = _row_str(row, "criterion_id")
    group_id = _row_str(row, "group_id")
    group = profile.criteria.group(group_id)

    # Build the criterion text from the graph row and the optional enrichment.
    parts = [str(row.get("text") or "").strip()]
    section = enrichment.get(criterion_id)
    if section:
        parts.append(section.get("summary", ""))
        parts.extend(section.get("statements", []))
    related = [name for name in row.get("related") or [] if name]
    if related:
        parts.append("Related framework entities: " + ", ".join(sorted(related)) + ".")
    text = " ".join(part for part in parts if part).strip()

    weight = row.get("weight")
    return Criterion(
        criterion_id=criterion_id,
        group_id=group_id,
        kind=str(row.get("kind") or group.kind),
        title=str(row.get("title") or group.name),
        text=text or group.name,
        weight=float(weight) if isinstance(weight, (int, float)) and weight >= 0 else 1.0,
        source_refs=tuple(str(ref) for ref in row.get("source_refs") or [] if ref),
        metadata={"related": related} if related else {},
        subgroup=str(row.get("subgroup") or "").strip(),
    )


def _load_enrichment(path_value: Optional[str]) -> Dict[str, Dict[str, Any]]:
    """Map section_id to its title, summary and key statements from processed JSON."""
    if not path_value:
        return {}
    path = workspace_path(path_value)
    try:
        with path.open(encoding="utf-8") as graph_file:
            document = json.load(graph_file)
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"Could not read processed graph JSON {path}: {error}") from error

    sections: Dict[str, Dict[str, Any]] = {}
    for section in document.get("sections", []):
        if not isinstance(section, dict) or not section.get("section_id"):
            continue
        sections[section["section_id"]] = {
            "title": section.get("title", ""),
            "summary": section.get("summary", ""),
            "statements": [
                statement.get("statement", "")
                for statement in section.get("key_statements", [])
                if isinstance(statement, dict) and statement.get("statement")
            ],
        }
    return sections


def _ordered(criteria: List[Criterion], group_ids: Sequence[str]) -> List[Criterion]:
    """Keep criteria in the order of the requested groups for stable reports."""
    position = {group_id: index for index, group_id in enumerate(group_ids)}
    return sorted(criteria, key=lambda item: (position.get(item.group_id, len(position)), natural_key(item.criterion_id)))


def _row_str(row: Mapping[str, Any], key: str) -> str:
    value = row.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Criteria query rows must return a non-empty '{key}' column.")
    return value.strip()


__all__ = [
    "CriteriaProvider",
    "KuzuCriteriaProvider",
    "Neo4jCypherCriteriaProvider",
    "ProcessedJsonCriteriaProvider",
    "criteria_version",
]
