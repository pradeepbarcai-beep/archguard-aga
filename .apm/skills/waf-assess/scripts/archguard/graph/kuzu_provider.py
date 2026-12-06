"""Embedded Kùzu graph database criteria provider for ArchGuard.

Provides zero-dependency, in-process graph querying for environments
where Docker and a local/remote Neo4j database cannot be run.
"""

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

try:
    import kuzu
except ImportError:
    kuzu = None

from archguard.config.settings import settings, workspace_dir

logger = logging.getLogger("archguard.graph.kuzu")

_kuzu_db = None
_kuzu_conn = None


def is_kuzu_available() -> bool:
    """Return True if the kuzu Python package is installed."""
    return kuzu is not None


def find_processed_data_dir() -> Optional[Path]:
    """Locate the data/processed directory holding graph JSON files."""
    candidates = [
        workspace_dir() / "data" / "processed",
        Path(__file__).resolve().parents[5] / "data" / "processed",
    ]
    # Check apm_modules if installed as an APM package
    for path in (workspace_dir() / "apm_modules").glob("**/data/processed"):
        if path.is_dir():
            candidates.append(path)

    for candidate in candidates:
        if candidate.is_dir() and any(candidate.glob("*.json")):
            return candidate.resolve()
    return None


def ensure_kuzu_database(db_path: Optional[Path] = None) -> Any:
    """Ensure the Kùzu database exists and contains the WAF knowledge graph.

    Returns the initialized kuzu.Database instance.
    """
    global _kuzu_db, _kuzu_conn
    if not is_kuzu_available():
        raise ImportError(
            "The 'kuzu' package is required for the embedded graph backend. "
            "Install it with 'pip install kuzu'."
        )

    if _kuzu_db is not None:
        return _kuzu_db

    effective_path = db_path or settings.kuzu_db_path
    db_file_or_dir = effective_path if str(effective_path) == "" else str(effective_path)

    if str(effective_path) != "":
        Path(effective_path).parent.mkdir(parents=True, exist_ok=True)

    _kuzu_db = kuzu.Database(db_file_or_dir)
    _kuzu_conn = kuzu.Connection(_kuzu_db)

    # Check if table already exists
    table_exists = False
    try:
        res = _kuzu_conn.execute("MATCH (n:KgNode) RETURN count(n) AS c")
        if res.has_next() and res.get_next()[0] > 0:
            table_exists = True
    except Exception:
        table_exists = False

    if not table_exists:
        _populate_kuzu_from_json(_kuzu_conn)

    return _kuzu_db


def get_kuzu_connection() -> Any:
    """Return a Kùzu connection to the configured database."""
    global _kuzu_conn
    if _kuzu_conn is None:
        ensure_kuzu_database()
    return _kuzu_conn


def count_kuzu_nodes() -> int:
    """Return the total number of KgNode nodes in the Kùzu database."""
    try:
        conn = get_kuzu_connection()
        res = conn.execute("MATCH (n:KgNode) RETURN count(n) AS c")
        return int(res.get_next()[0]) if res.has_next() else 0
    except Exception as error:
        logger.warning(f"Could not count Kùzu nodes: {error}")
        return 0


def _populate_kuzu_from_json(conn: Any) -> None:
    """Load schema and records from data/processed/*.json into Kùzu."""
    data_dir = find_processed_data_dir()
    if not data_dir:
        logger.warning(
            "Could not locate 'data/processed' directory containing graph JSON files. "
            "Kùzu database will remain empty until graph files are available."
        )
        return

    logger.info(f"Populating embedded Kùzu graph database from {data_dir}...")
    try:
        conn.execute(
            """CREATE NODE TABLE KgNode(
                id STRING,
                type STRING,
                name STRING,
                toc_number STRING,
                summary STRING,
                full_text STRING,
                PRIMARY KEY(id)
            )"""
        )
        conn.execute("CREATE REL TABLE Rel(FROM KgNode TO KgNode, type STRING)")
    except Exception as schema_error:
        logger.debug(f"Kùzu schema creation note: {schema_error}")

    nodes: Dict[str, Dict[str, Any]] = {}
    relationships: List[Dict[str, Any]] = []

    for file_path in sorted(data_dir.glob("*.json")):
        try:
            with file_path.open(encoding="utf-8") as f:
                payload = json.load(f)
        except Exception as read_err:
            logger.warning(f"Skipping unreadable graph file {file_path}: {read_err}")
            continue

        for n in payload.get("nodes", []):
            nid = n.get("id")
            if not nid:
                continue
            props = n.get("properties", {})
            nodes[nid] = {
                "id": str(nid),
                "type": str(n.get("type") or "KgNode"),
                "name": str(n.get("name") or ""),
                "toc_number": str(props.get("toc_number") or ""),
                "summary": str(props.get("summary") or ""),
                "full_text": str(props.get("full_text") or ""),
            }

        for r in payload.get("relationships", []):
            relationships.append(r)

    # Insert nodes and relationships within a single transaction for maximum speed
    conn.execute("BEGIN TRANSACTION")
    for node in nodes.values():
        conn.execute(
            "CREATE (n:KgNode {id: $id, type: $type, name: $name, toc_number: $toc_number, summary: $summary, full_text: $full_text})",
            node,
        )

    rel_count = 0
    for r in relationships:
        src = r.get("source")
        tgt = r.get("target")
        rtype = r.get("type") or "RELATED"
        if src in nodes and tgt in nodes:
            conn.execute(
                "MATCH (s:KgNode {id: $src}), (t:KgNode {id: $tgt}) CREATE (s)-[:Rel {type: $type}]->(t)",
                {"src": src, "tgt": tgt, "type": rtype},
            )
            rel_count += 1
    conn.execute("COMMIT")

    logger.info(f"Loaded {len(nodes)} nodes and {rel_count} relationships into Kùzu.")


def _fetch_graph_cache() -> Tuple[Dict[str, Dict[str, Any]], Dict[str, List[str]]]:
    """Fetch nodes and product links in one fast batch query for in-memory resolution."""
    conn = get_kuzu_connection()
    res_nodes = conn.execute("MATCH (n:KgNode) RETURN n.id, n.type, n.name, n.toc_number, n.summary, n.full_text")
    nodes_by_id: Dict[str, Dict[str, Any]] = {}
    while res_nodes.has_next():
        row = res_nodes.get_next()
        nodes_by_id[row[0]] = {
            "id": row[0],
            "type": row[1],
            "name": row[2],
            "toc_number": row[3],
            "summary": row[4],
            "full_text": row[5],
        }

    res_rels = conn.execute(
        """MATCH (s:KgNode)-[r:Rel]->(t:KgNode)
        WHERE r.type = 'RECOMMENDS_PRODUCT'
        RETURN s.id, t.name"""
    )
    products_by_rec: Dict[str, List[str]] = {}
    while res_rels.has_next():
        sid, pname = res_rels.get_next()
        if pname:
            products_by_rec.setdefault(sid, []).append(pname)

    return nodes_by_id, products_by_rec


def load_kuzu_checklist_rows(group_ids: Sequence[str]) -> List[Dict[str, Any]]:
    """Return checklist criteria rows from Kùzu matching Neo4jCypher output."""
    nodes_by_id, products_by_rec = _fetch_graph_cache()
    rows = []

    for gid in group_ids:
        g = nodes_by_id.get(gid)
        if not g:
            continue
        gtoc = g["toc_number"]
        gtype = g["type"]

        is_perspective = (gtype == "Perspective") or (gid in ("sec-10", "sec-11"))
        gtoc_parts = len(gtoc.split(".")) if gtoc else 1
        target_depth = gtoc_parts + 2 if is_perspective else gtoc_parts + 1

        # Locate principles matching depth requirements
        principles = []
        for n in nodes_by_id.values():
            ntoc = n["toc_number"]
            if ntoc.startswith(gtoc + ".") and n["name"] != "Contributors":
                if len(ntoc.split(".")) == target_depth:
                    if not is_perspective and n["type"] not in ("Principle", "PerspectivePrinciple"):
                        continue
                    principles.append(n)
        principles.sort(key=lambda p: p["toc_number"])

        for p in principles:
            pid = p["id"]
            pname = p["name"]
            ptoc = p["toc_number"]

            recs = [
                n
                for n in nodes_by_id.values()
                if n["type"] == "Recommendation" and n["toc_number"].startswith(ptoc + ".")
            ]
            recs.sort(key=lambda r: r["id"])

            if not recs:
                # Fallback to principle itself
                prods = products_by_rec.get(pid, [])
                items = [{"id": pid, "name": pname, "summary": p["summary"], "full_text": "", "prods": prods}]
            else:
                items = [
                    {
                        "id": r["id"],
                        "name": r["name"],
                        "summary": r["summary"],
                        "full_text": r["full_text"],
                        "prods": products_by_rec.get(r["id"], []),
                    }
                    for r in recs
                ]

            item_count = len(items)
            weight = 1.0 / item_count if item_count > 0 else 1.0

            for item in items:
                prod_names = [name for name in item["prods"] if name]
                summary_text = item["summary"] or (item["full_text"][:600] if item["full_text"] else "")
                if prod_names:
                    prod_str = ", ".join(sorted(set(prod_names)))
                    text = f"{summary_text} Products: {prod_str}.".strip()
                else:
                    text = summary_text.strip()

                iid = item["id"]
                rows.append(
                    {
                        "criterion_id": iid,
                        "group_id": gid,
                        "title": item["name"],
                        "text": text,
                        "weight": weight,
                        "source_refs": [iid, pid] if iid != pid else [pid],
                        "subgroup": pname,
                    }
                )

    return rows


def load_kuzu_pillar_rows(group_ids: Sequence[str]) -> List[Dict[str, Any]]:
    """Return pillar criteria rows from Kùzu matching Neo4jCypher output."""
    nodes_by_id, products_by_rec = _fetch_graph_cache()
    rows = []

    for gid in group_ids:
        g = nodes_by_id.get(gid)
        if not g:
            continue
        gtoc = g["toc_number"]

        # Principles under g
        principles = [
            n["name"]
            for n in nodes_by_id.values()
            if n["type"] in ("Principle", "PerspectivePrinciple")
            and n["toc_number"].startswith(gtoc + ".")
        ]
        principles.sort()

        # Related products under g or any descendant
        related_prods: Set[str] = set()
        for nid, n in nodes_by_id.items():
            if nid == gid or n["toc_number"].startswith(gtoc + "."):
                for prod in products_by_rec.get(nid, []):
                    related_prods.add(prod)

        text_parts = [g["summary"] or ""]
        if principles:
            text_parts.append(f"Principles: {'; '.join(principles)}.")
        text = " ".join(part for part in text_parts if part).strip()

        rows.append(
            {
                "criterion_id": gid,
                "group_id": gid,
                "title": g["name"],
                "text": text,
                "source_refs": [gid],
                "related": sorted(related_prods),
            }
        )

    return rows


__all__ = [
    "count_kuzu_nodes",
    "ensure_kuzu_database",
    "find_processed_data_dir",
    "get_kuzu_connection",
    "is_kuzu_available",
    "load_kuzu_checklist_rows",
    "load_kuzu_pillar_rows",
]
