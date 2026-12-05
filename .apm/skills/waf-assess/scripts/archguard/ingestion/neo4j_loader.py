"""Load the knowledge graph section files from ``data/processed`` into Neo4j.

The loader reads the files written by ``kg_extraction`` (schema
``2.1-neo4j-graphrag``). All selected files are validated and merged in
memory before Neo4j is touched, so an invalid file never leaves the
database half-loaded or, with ``--clean``, empty.

A structural node ``sec-X...`` is owned by the file whose ``toc_number`` is
``X``: its properties win, and other files only fill missing keys. Every
node gets the base label ``KgNode`` plus its type label. Relationships to
nodes of files that are not loaded attach to placeholder nodes, which are
completed when the owning file is loaded.
"""

import argparse
import json
import math
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from neo4j import Driver, ManagedTransaction, Session

from archguard.config.settings import settings
from ..graph.client import ensure_ready, get_driver


SUPPORTED_SCHEMA_VERSIONS = ("2.1-neo4j-graphrag",)
# Relative to the workspace (the current working directory).
DEFAULT_INPUT_DIR = Path("data/processed")
BASE_LABEL = "KgNode"
_SCHEMA_PREFIX = "archguard_"
_ID_CONSTRAINT = f"{_SCHEMA_PREFIX}kgnode_id_unique"
_TEXT_INDEX = f"{_SCHEMA_PREFIX}kgnode_text"
_TEXT_PROPERTIES = ("name", "summary", "full_text", "row_text", "visual_description")
_NODE_ID_PATTERN = re.compile(r"[a-z0-9]+(?:[-.][a-z0-9]+)*\Z")
_NODE_TYPE_PATTERN = re.compile(r"[A-Z][A-Za-z0-9]*\Z")
_RELATIONSHIP_TYPE_PATTERN = re.compile(r"[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*\Z")
_SECTION_ID_PATTERN = re.compile(r"sec-(\d+)(?:\.[0-9.]+)?\Z")
_RESERVED_NODE_KEYS = {"id", "type", "name", "source_file", "placeholder"}
_DEFAULT_BATCH_SIZE = 500
_DELETE_ROWS_PER_TRANSACTION = 10_000


@dataclass(frozen=True)
class GraphFile:
    """One validated section file."""

    path: Path
    toc_number: str
    nodes: Tuple[Dict[str, Any], ...]
    relationships: Tuple[Dict[str, Any], ...]
    external_refs: Tuple[str, ...]


@dataclass(frozen=True)
class MergedGraph:
    """The merged graph of the selected files, grouped for batched writes.

    ``node_groups`` maps ``(label, owned)`` to node records. Owned records
    overwrite existing properties; the others only fill nodes that have no
    data yet.
    """

    files: Tuple[GraphFile, ...]
    node_groups: Dict[Tuple[str, bool], List[Dict[str, Any]]]
    relationship_groups: Dict[str, List[Dict[str, Any]]]
    placeholder_ids: Tuple[str, ...]

    @property
    def node_count(self) -> int:
        return sum(len(records) for records in self.node_groups.values())

    @property
    def relationship_count(self) -> int:
        return sum(len(records) for records in self.relationship_groups.values())

    @property
    def labels(self) -> Tuple[str, ...]:
        return tuple(sorted({label for label, _ in self.node_groups}))


@dataclass(frozen=True)
class LoadSummary:
    """Counts of graph records submitted to Neo4j."""

    files: Tuple[str, ...]
    nodes_merged: int
    relationships_merged: int
    labels: Tuple[str, ...]
    placeholders: int
    cleaned: bool


def discover_graph_files(
    input_dir: Path, sections: Optional[Sequence[str]] = None
) -> Tuple[List[Path], List[Path]]:
    """Return ``(selected, skipped)`` graph files in ``input_dir``.

    Files with a supported ``metadata.schema_version`` are selected, all of
    them or only those whose ``toc_number`` is in ``sections``. Other JSON
    files are returned as skipped.
    """
    directory = Path(input_dir)
    if not directory.is_dir():
        raise ValueError(f"Input directory {directory} does not exist.")
    by_section: Dict[str, Path] = {}
    skipped: List[Path] = []
    for path in sorted(directory.glob("*.json")):
        try:
            metadata = json.loads(path.read_text(encoding="utf-8")).get("metadata")
        except (OSError, ValueError, AttributeError):
            metadata = None
        if not isinstance(metadata, dict) or metadata.get("schema_version") not in SUPPORTED_SCHEMA_VERSIONS:
            skipped.append(path)
            continue
        number = _toc_number(metadata.get("toc_number"), str(path))
        if number in by_section:
            raise ValueError(f"{path} and {by_section[number]} both contain section {number}.")
        by_section[number] = path

    ordered = sorted(by_section, key=int)
    if sections is None:
        return [by_section[number] for number in ordered], skipped
    requested = list(dict.fromkeys(_toc_number(value, "--sections") for value in sections))
    unknown = [number for number in requested if number not in by_section]
    if unknown:
        raise ValueError(
            f"Unknown section(s) {', '.join(unknown)} in {directory}; "
            f"available: {', '.join(ordered) or 'none'}."
        )
    return [by_section[number] for number in requested], skipped


def read_graph_file(json_path: Path) -> GraphFile:
    """Read and validate one section file."""
    path = Path(json_path)
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(
            f"Invalid graph JSON in {path} at line {error.lineno}, "
            f"column {error.colno}: {error.msg}"
        ) from error
    except OSError as error:
        raise ValueError(f"Could not read {path}: {error}") from error

    if not isinstance(document, dict):
        raise ValueError(f"Graph JSON in {path} must contain a top-level object.")
    metadata = document.get("metadata")
    if not isinstance(metadata, dict):
        raise ValueError(f"Graph JSON in {path} must contain a 'metadata' object.")
    if metadata.get("schema_version") not in SUPPORTED_SCHEMA_VERSIONS:
        raise ValueError(
            f"{path} has schema_version {metadata.get('schema_version')!r}; "
            f"supported: {', '.join(SUPPORTED_SCHEMA_VERSIONS)}."
        )
    for key in ("nodes", "relationships"):
        if not isinstance(document.get(key), list):
            raise ValueError(f"Graph JSON in {path} must contain a '{key}' array.")
    external = metadata.get("external_references", [])
    if not isinstance(external, list) or not all(isinstance(item, str) for item in external):
        raise ValueError(f"{path}: metadata.external_references must be a list of strings.")

    nodes: Dict[str, Dict[str, Any]] = {}
    for index, node in enumerate(document["nodes"]):
        context = f"{path}: nodes[{index}]"
        if not isinstance(node, dict):
            raise ValueError(f"{context} must be an object.")
        node_id = _node_id(node, "id", context)
        if node_id in nodes:
            raise ValueError(f"{context}.id duplicates node '{node_id}'.")
        node_type = _required_string(node, "type", context)
        if not _NODE_TYPE_PATTERN.fullmatch(node_type) or node_type == BASE_LABEL:
            raise ValueError(f"{context}.type {node_type!r} must be a PascalCase label other than {BASE_LABEL}.")
        properties = _validate_properties(node.get("properties", {}), context)
        conflicting = _RESERVED_NODE_KEYS.intersection(properties)
        if conflicting:
            raise ValueError(f"{context}.properties cannot use reserved keys: {', '.join(sorted(conflicting))}.")
        nodes[node_id] = {
            "id": node_id,
            "type": node_type,
            "name": _required_string(node, "name", context),
            "properties": properties,
        }

    allowed_endpoints = set(nodes).union(external)
    relationships = []
    for index, relationship in enumerate(document["relationships"]):
        context = f"{path}: relationships[{index}]"
        if not isinstance(relationship, dict):
            raise ValueError(f"{context} must be an object.")
        relationship_type = _required_string(relationship, "type", context)
        if not _RELATIONSHIP_TYPE_PATTERN.fullmatch(relationship_type):
            raise ValueError(f"{context}.type {relationship_type!r} must be SCREAMING_SNAKE_CASE.")
        endpoints = {key: _node_id(relationship, key, context) for key in ("source", "target")}
        for key, endpoint in endpoints.items():
            if endpoint not in allowed_endpoints:
                raise ValueError(
                    f"{context}.{key} references unknown node '{endpoint}' "
                    "(not in nodes or metadata.external_references)."
                )
        relationships.append({
            **endpoints,
            "type": relationship_type,
            "properties": _validate_properties(relationship.get("properties", {}), context),
        })

    return GraphFile(
        path=path,
        toc_number=_toc_number(metadata.get("toc_number"), f"{path}: metadata"),
        nodes=tuple(nodes.values()),
        relationships=tuple(relationships),
        external_refs=tuple(external),
    )


def merge_graph_files(files: Sequence[GraphFile]) -> MergedGraph:
    """Merge validated files; owner files win and the others fill gaps in file order."""
    if not files:
        raise ValueError("No graph files to load.")
    numbers = [graph_file.toc_number for graph_file in files]
    duplicates = sorted({number for number in numbers if numbers.count(number) > 1}, key=int)
    if duplicates:
        raise ValueError(f"Section(s) {', '.join(duplicates)} are selected more than once.")

    records: Dict[str, List[Tuple[GraphFile, Dict[str, Any]]]] = defaultdict(list)
    for graph_file in files:
        for node in graph_file.nodes:
            records[node["id"]].append((graph_file, node))

    node_groups: Dict[Tuple[str, bool], List[Dict[str, Any]]] = defaultdict(list)
    for node_id, entries in records.items():
        types = {node["type"] for _, node in entries}
        if len(types) > 1:
            sources = ", ".join(f"{graph_file.path.name} ({node['type']})" for graph_file, node in entries)
            raise ValueError(f"Node '{node_id}' has conflicting types: {sources}.")
        owner = _owner_section(node_id)
        # The owner's record goes first so its values win; sorted() is stable.
        entries = sorted(entries, key=lambda entry: entry[0].toc_number != owner)
        first_file, first = entries[0]
        properties: Dict[str, Any] = {}
        for _, node in entries:
            for key, value in node["properties"].items():
                properties.setdefault(key, value)
        owned = owner is None or first_file.toc_number == owner
        node_groups[(first["type"], owned)].append({
            "id": node_id,
            "properties": {
                **properties,
                "id": node_id,
                "type": first["type"],
                "name": first["name"],
                "source_file": first_file.path.name,
            },
        })

    relationships: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    for graph_file in files:
        for relationship in graph_file.relationships:
            key = (relationship["source"], relationship["type"], relationship["target"])
            existing = relationships.setdefault(key, {
                "source": relationship["source"],
                "target": relationship["target"],
                "properties": {},
            })
            for name, value in relationship["properties"].items():
                existing["properties"].setdefault(name, value)
    relationship_groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for (_, relationship_type, _), record in relationships.items():
        relationship_groups[relationship_type].append(record)

    placeholders = sorted({
        endpoint
        for record in relationships.values()
        for endpoint in (record["source"], record["target"])
        if endpoint not in records
    })
    return MergedGraph(
        files=tuple(files),
        node_groups=dict(node_groups),
        relationship_groups=dict(relationship_groups),
        placeholder_ids=tuple(placeholders),
    )


def prepare_graph(paths: Sequence[Path]) -> MergedGraph:
    """Read, validate and merge graph files without touching Neo4j."""
    return merge_graph_files([read_graph_file(path) for path in paths])


def clean_database(session: Session) -> None:
    """Delete every node and relationship, then drop all ArchGuard constraints and indexes."""
    session.run(
        "MATCH (node) CALL (node) { DETACH DELETE node } "
        f"IN TRANSACTIONS OF {_DELETE_ROWS_PER_TRANSACTION} ROWS"
    ).consume()
    for name in _schema_names(session, "CONSTRAINTS"):
        session.run(f"DROP CONSTRAINT {_quote_identifier(name)} IF EXISTS").consume()
    # Indexes that back a constraint are dropped with the constraint.
    for name in _schema_names(session, "INDEXES", "AND owningConstraint IS NULL"):
        session.run(f"DROP INDEX {_quote_identifier(name)} IF EXISTS").consume()


def load_graph(
    graph: MergedGraph,
    *,
    driver: Optional[Driver] = None,
    clean: bool = False,
    batch_size: int = _DEFAULT_BATCH_SIZE,
) -> LoadSummary:
    """Write a merged graph to Neo4j, optionally cleaning the database first."""
    _check_batch_size(batch_size)
    active_driver = driver if driver is not None else get_driver()
    with active_driver.session(database=settings.neo4j_database) as session:
        if clean:
            clean_database(session)
        _create_schema(session)

        for batch in _batches([{"id": node_id} for node_id in graph.placeholder_ids], batch_size):
            session.execute_write(_merge_placeholder_batch, [item["id"] for item in batch])

        nodes_merged = 0
        for (label, owned), records in sorted(graph.node_groups.items()):
            for batch in _batches(records, batch_size):
                nodes_merged += session.execute_write(_merge_node_batch, label, owned, batch)

        relationships_merged = 0
        for relationship_type, records in sorted(graph.relationship_groups.items()):
            for batch in _batches(records, batch_size):
                relationships_merged += session.execute_write(
                    _merge_relationship_batch, relationship_type, batch
                )

        placeholders = session.execute_read(_count_placeholders)

    return LoadSummary(
        files=tuple(graph_file.path.name for graph_file in graph.files),
        nodes_merged=nodes_merged,
        relationships_merged=relationships_merged,
        labels=graph.labels,
        placeholders=placeholders,
        cleaned=clean,
    )


def load_graph_files(
    paths: Sequence[Path],
    *,
    driver: Optional[Driver] = None,
    clean: bool = False,
    batch_size: int = _DEFAULT_BATCH_SIZE,
) -> LoadSummary:
    """Validate and merge graph files, then load them into Neo4j."""
    _check_batch_size(batch_size)
    return load_graph(prepare_graph(paths), driver=driver, clean=clean, batch_size=batch_size)


def _check_batch_size(batch_size: int) -> None:
    if isinstance(batch_size, bool) or not isinstance(batch_size, int) or batch_size < 1:
        raise ValueError("batch_size must be a positive integer.")


def _toc_number(value: Any, context: str) -> str:
    text = str(value if value is not None else "").strip().rstrip(".")
    if not text.isdigit():
        raise ValueError(f"{context}: toc_number {value!r} must be a top-level section number such as 4.")
    return str(int(text))


def _owner_section(node_id: str) -> Optional[str]:
    match = _SECTION_ID_PATTERN.fullmatch(node_id)
    return str(int(match.group(1))) if match else None


def _node_id(record: Mapping[str, Any], key: str, context: str) -> str:
    value = _required_string(record, key, context)
    if not _NODE_ID_PATTERN.fullmatch(value):
        raise ValueError(f"{context}.{key} {value!r} must be lowercase kebab-case (dots allowed).")
    return value


def _required_string(record: Mapping[str, Any], key: str, context: str) -> str:
    value = record.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{context}.{key} must be a non-empty string.")
    return value.strip()


def _validate_properties(value: Any, context: str) -> Dict[str, Any]:
    """Keep Neo4j-compatible values; nested objects are stored as ``<key>_json`` strings."""
    if not isinstance(value, dict):
        raise ValueError(f"{context}.properties must be an object.")

    properties: Dict[str, Any] = {}
    for key, property_value in value.items():
        if not isinstance(key, str) or not key:
            raise ValueError(f"{context}.properties keys must be non-empty strings.")
        if property_value is None or isinstance(property_value, (str, bool, int)):
            properties[key] = property_value
        elif isinstance(property_value, float):
            if not math.isfinite(property_value):
                raise ValueError(
                    f"{context}.properties.{key} must be a finite number."
                )
            properties[key] = property_value
        elif isinstance(property_value, dict):
            properties[f"{key}_json"] = json.dumps(property_value, ensure_ascii=False, sort_keys=True)
        elif isinstance(property_value, list) and all(
            item is not None and type(item) in (str, bool, int, float)
            for item in property_value
        ):
            if property_value and not all(
                type(item) is type(property_value[0]) for item in property_value
            ):
                raise ValueError(
                    f"{context}.properties.{key} must contain one scalar type."
                )
            if any(
                isinstance(item, float) and not math.isfinite(item)
                for item in property_value
            ):
                raise ValueError(
                    f"{context}.properties.{key} must contain finite numbers."
                )
            properties[key] = property_value
        else:
            raise ValueError(
                f"{context}.properties.{key} must be a Neo4j-compatible scalar, "
                "a list of scalars of one type, or an object."
            )
    return properties


def _schema_names(session: Session, kind: str, condition: str = "") -> List[str]:
    result = session.run(
        f"SHOW {kind} YIELD * WHERE name STARTS WITH $prefix {condition} RETURN name",
        prefix=_SCHEMA_PREFIX,
    )
    return [record["name"] for record in result]


def _create_schema(session: Session) -> None:
    legacy = [name for name in _schema_names(session, "CONSTRAINTS") if name != _ID_CONSTRAINT]
    if legacy:
        raise RuntimeError(
            "The database has constraints from the legacy graph format "
            f"({', '.join(sorted(legacy))}); load again with --clean."
        )
    base_label = _quote_identifier(BASE_LABEL)
    session.run(
        f"CREATE CONSTRAINT {_quote_identifier(_ID_CONSTRAINT)} IF NOT EXISTS "
        f"FOR (node:{base_label}) REQUIRE node.id IS UNIQUE"
    ).consume()
    session.run(
        f"CREATE FULLTEXT INDEX {_quote_identifier(_TEXT_INDEX)} IF NOT EXISTS "
        f"FOR (node:{base_label}) ON EACH ["
        + ", ".join(f"node.{name}" for name in _TEXT_PROPERTIES)
        + "]"
    ).consume()


def _merge_placeholder_batch(transaction: ManagedTransaction, node_ids: Sequence[str]) -> int:
    result = transaction.run(
        f"UNWIND $ids AS id MERGE (node:{_quote_identifier(BASE_LABEL)} {{id: id}}) "
        "ON CREATE SET node.placeholder = true "
        "RETURN count(node) AS merged_count",
        ids=list(node_ids),
    ).single()
    return 0 if result is None else result["merged_count"]


def _merge_node_batch(
    transaction: ManagedTransaction,
    label: str,
    owned: bool,
    records: Sequence[Mapping[str, Any]],
) -> int:
    # Records not owned by a loaded file only fill new or placeholder nodes (no type yet).
    properties = "item.properties" if owned else (
        "CASE WHEN node.type IS NULL THEN item.properties ELSE {} END"
    )
    result = transaction.run(
        f"UNWIND $nodes AS item "
        f"MERGE (node:{_quote_identifier(BASE_LABEL)} {{id: item.id}}) "
        f"SET node += {properties} "
        f"SET node:{_quote_identifier(label)} "
        "REMOVE node.placeholder "
        "RETURN count(node) AS merged_count",
        nodes=list(records),
    ).single()
    if result is None or result["merged_count"] != len(records):
        raise RuntimeError(
            f"Neo4j merged an unexpected number of {label} nodes."
        )
    return result["merged_count"]


def _merge_relationship_batch(
    transaction: ManagedTransaction,
    relationship_type: str,
    records: Sequence[Mapping[str, Any]],
) -> int:
    base_label = _quote_identifier(BASE_LABEL)
    result = transaction.run(
        f"UNWIND $relationships AS item "
        f"MATCH (source:{base_label} {{id: item.source}}) "
        f"MATCH (target:{base_label} {{id: item.target}}) "
        f"MERGE (source)-[relationship:{_quote_identifier(relationship_type)}]->(target) "
        "SET relationship += item.properties "
        "RETURN count(relationship) AS merged_count",
        relationships=list(records),
    ).single()
    if result is None or result["merged_count"] != len(records):
        raise RuntimeError(
            f"Neo4j failed to match all {relationship_type} relationship endpoints in a batch."
        )
    return result["merged_count"]


def _count_placeholders(transaction: ManagedTransaction) -> int:
    record = transaction.run(
        f"MATCH (node:{_quote_identifier(BASE_LABEL)}) WHERE node.placeholder "
        "RETURN count(node) AS placeholder_count"
    ).single()
    return 0 if record is None else int(record["placeholder_count"])


def _quote_identifier(identifier: str) -> str:
    return "`" + identifier.replace("`", "``") + "`"


def _batches(
    records: Sequence[Dict[str, Any]], batch_size: int
) -> Sequence[Sequence[Dict[str, Any]]]:
    return [
        records[start:start + batch_size]
        for start in range(0, len(records), batch_size)
    ]


def _print_plan(graph: MergedGraph, skipped: Sequence[Path], clean: bool) -> None:
    for path in skipped:
        print(f"Skipped {path.name}: not a {' / '.join(SUPPORTED_SCHEMA_VERSIONS)} graph file.")
    for graph_file in graph.files:
        print(f"{graph_file.toc_number:>3}. {graph_file.path.name}: "
              f"{len(graph_file.nodes)} nodes, {len(graph_file.relationships)} relationships")
    print(f"Merged: {graph.node_count} nodes, {graph.relationship_count} relationships, "
          f"{len(graph.labels)} labels ({', '.join(graph.labels)}).")
    if graph.placeholder_ids:
        print(f"Placeholders for nodes of files that are not loaded: {', '.join(graph.placeholder_ids)}.")
    if clean:
        print(f"--clean deletes ALL data in database '{settings.neo4j_database}' before loading.")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="*", type=Path,
                        help="Graph files to load (default: every supported file in --input-dir).")
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_INPUT_DIR,
                        help="Directory searched when no files are given (default: data/processed).")
    parser.add_argument("--sections", nargs="+", metavar="N",
                        help="Load only the files of these top-level sections, for example: 4 10.")
    parser.add_argument("--clean", action="store_true",
                        help="Delete ALL data and ArchGuard constraints/indexes in the database first.")
    parser.add_argument("--yes", action="store_true", help="Do not ask for confirmation with --clean.")
    parser.add_argument("--dry-run", action="store_true",
                        help="Validate and merge the files and print the plan without connecting to Neo4j.")
    parser.add_argument(
        "--batch-size",
        type=int,
        default=_DEFAULT_BATCH_SIZE,
        help=f"Records per Neo4j transaction (default: {_DEFAULT_BATCH_SIZE}).",
    )
    arguments = parser.parse_args(argv)
    if arguments.files and arguments.sections:
        parser.error("give either files or --sections, not both.")

    try:
        _check_batch_size(arguments.batch_size)
        if arguments.files:
            paths, skipped = list(arguments.files), []
        else:
            paths, skipped = discover_graph_files(arguments.input_dir, arguments.sections)
        graph = prepare_graph(paths)
    except ValueError as error:
        print(f"Could not prepare the load: {error}", file=sys.stderr)
        return 1

    _print_plan(graph, skipped, arguments.clean)
    if arguments.dry_run:
        return 0
    if arguments.clean and not arguments.yes:
        answer = input(f"Delete ALL data in database '{settings.neo4j_database}'? [y/N] ")
        if answer.strip().lower() not in ("y", "yes"):
            print("Aborted.", file=sys.stderr)
            return 1

    try:
        ensure_ready()
    except RuntimeError as error:
        print(f"Neo4j is not available: {error}", file=sys.stderr)
        return 1
    try:
        summary = load_graph(graph, clean=arguments.clean, batch_size=arguments.batch_size)
    except RuntimeError as error:
        print(f"Load failed: {error}", file=sys.stderr)
        return 1
    print(
        f"Loaded {len(summary.files)} files: {summary.nodes_merged} nodes, "
        f"{summary.relationships_merged} relationships, {summary.placeholders} placeholders "
        f"into {settings.neo4j_database}" + (" (cleaned first)." if summary.cleaned else ".")
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "BASE_LABEL",
    "DEFAULT_INPUT_DIR",
    "GraphFile",
    "LoadSummary",
    "MergedGraph",
    "SUPPORTED_SCHEMA_VERSIONS",
    "clean_database",
    "discover_graph_files",
    "load_graph",
    "load_graph_files",
    "main",
    "merge_graph_files",
    "prepare_graph",
    "read_graph_file",
]
