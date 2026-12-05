"""Focused tests for graph file validation, merging and Neo4j query construction."""

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional
from unittest.mock import MagicMock, patch

from archguard.ingestion import neo4j_loader
from archguard.ingestion.neo4j_loader import (
    discover_graph_files,
    load_graph_files,
    merge_graph_files,
    prepare_graph,
    read_graph_file,
)


def node(node_id: str, node_type: str, name: str, **properties: Any) -> Dict[str, Any]:
    return {"id": node_id, "type": node_type, "name": name, "properties": properties}


def relationship(source: str, target: str, relationship_type: str) -> Dict[str, Any]:
    return {"source": source, "target": target, "type": relationship_type}


class Neo4jLoaderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.directory = Path(self.temporary_directory.name)
        self.overview_path = self.write_section("02", "2", [
            node("sec-2", "Section", "Agent skills", summary="Skills overview."),
            node("sec-4", "Pillar", "Operational excellence (stub)", summary="Stub."),
            node("row-1", "TableRow", "Row 1", row_index=1, columns={"Pillar": "Ops"}),
        ], [
            relationship("sec-0", "sec-2", "HAS_SECTION"),
            relationship("row-1", "sec-4", "MAPS_TO_SKILL"),
        ], external=["sec-0"])
        self.pillar_path = self.write_section("04", "4", [
            node("sec-4", "Pillar", "Operational excellence", summary="Full pillar.", anchor_id="ops"),
            node("sec-4.4.3.1", "Recommendation", "Define SLOs", summary="SLOs."),
        ], [
            relationship("sec-4", "sec-4.4.3.1", "HAS_RECOMMENDATION"),
        ])

    def write_section(
        self,
        stem: str,
        toc_number: str,
        nodes: List[Dict[str, Any]],
        relationships: List[Dict[str, Any]],
        external: Optional[List[str]] = None,
    ) -> Path:
        metadata: Dict[str, Any] = {"schema_version": "2.1-neo4j-graphrag", "toc_number": toc_number}
        if external:
            metadata["external_references"] = external
        return self.write_json(f"graph_{stem}.json", {
            "metadata": metadata, "nodes": nodes, "relationships": relationships,
        })

    def write_json(self, name: str, document: object) -> Path:
        path = self.directory / name
        path.write_text(json.dumps(document), encoding="utf-8")
        return path

    def create_driver(self) -> tuple:
        driver = MagicMock()
        session = MagicMock()
        transaction = MagicMock()
        session.__enter__.return_value = session
        transaction.run.side_effect = lambda *_, **parameters: MagicMock(
            single=MagicMock(return_value={
                "merged_count": len(
                    parameters.get("nodes", parameters.get("relationships", parameters.get("ids", [])))
                ),
                "placeholder_count": 0,
            })
        )
        session.execute_write.side_effect = lambda callback, *args: callback(transaction, *args)
        session.execute_read.side_effect = lambda callback, *args: callback(transaction, *args)
        driver.session.return_value = session
        return driver, session, transaction

    def merged_nodes(self, graph) -> Dict[str, Dict[str, Any]]:
        return {
            record["id"]: {**record["properties"], "_owned": owned}
            for (_, owned), records in graph.node_groups.items()
            for record in records
        }

    def test_accepts_dotted_ids_and_stores_nested_objects_as_json(self) -> None:
        graph_file = read_graph_file(self.overview_path)
        row = next(item for item in graph_file.nodes if item["id"] == "row-1")
        self.assertEqual(row["properties"]["columns_json"], '{"Pillar": "Ops"}')
        self.assertNotIn("columns", row["properties"])
        self.assertIn("sec-4.4.3.1", [item["id"] for item in read_graph_file(self.pillar_path).nodes])

    def test_owner_file_wins_and_other_files_only_fill_gaps(self) -> None:
        nodes = self.merged_nodes(prepare_graph([self.overview_path, self.pillar_path]))

        pillar = nodes["sec-4"]
        self.assertEqual(pillar["name"], "Operational excellence")
        self.assertEqual(pillar["summary"], "Full pillar.")
        self.assertEqual(pillar["anchor_id"], "ops")
        self.assertEqual(pillar["source_file"], self.pillar_path.name)
        self.assertTrue(pillar["_owned"])

    def test_node_without_its_owner_file_is_loaded_as_fill_only(self) -> None:
        graph = prepare_graph([self.overview_path])

        self.assertFalse(self.merged_nodes(graph)["sec-4"]["_owned"])
        self.assertEqual(graph.placeholder_ids, ("sec-0",))

    def test_rejects_unknown_relationship_endpoint(self) -> None:
        path = self.write_section("05", "5", [node("sec-5", "Pillar", "Security")],
                                  [relationship("sec-5", "missing-node", "HAS_SECTION")])
        with self.assertRaisesRegex(ValueError, "unknown node 'missing-node'"):
            read_graph_file(path)

    def test_rejects_unsafe_labels_and_relationship_types(self) -> None:
        path = self.write_section("05", "5", [node("sec-5", "Pillar) DETACH DELETE", "Security")], [])
        with self.assertRaisesRegex(ValueError, "PascalCase"):
            read_graph_file(path)
        path = self.write_section("05", "5", [node("sec-5", "Pillar", "Security")],
                                  [relationship("sec-5", "sec-5", "HAS-SECTION")])
        with self.assertRaisesRegex(ValueError, "SCREAMING_SNAKE_CASE"):
            read_graph_file(path)
        path = self.write_section("05", "5", [node("sec-5", "KgNode", "Security")], [])
        with self.assertRaisesRegex(ValueError, "other than KgNode"):
            read_graph_file(path)

    def test_rejects_conflicting_node_types_across_files(self) -> None:
        path = self.write_section("05", "5", [node("sec-4", "Section", "Ops")], [])
        with self.assertRaisesRegex(ValueError, "conflicting types"):
            merge_graph_files([read_graph_file(self.pillar_path), read_graph_file(path)])

    def test_rejects_unsupported_schema_version(self) -> None:
        path = self.write_json("legacy.json", {"provenance": {}, "nodes": [], "relationships": []})
        with self.assertRaisesRegex(ValueError, "metadata"):
            read_graph_file(path)

    def test_discovery_selects_sections_and_skips_other_files(self) -> None:
        legacy = self.write_json("legacy.json", {"provenance": {}, "nodes": [], "relationships": []})

        selected, skipped = discover_graph_files(self.directory)
        self.assertEqual(selected, [self.overview_path, self.pillar_path])
        self.assertEqual(skipped, [legacy])

        selected, _ = discover_graph_files(self.directory, ["4"])
        self.assertEqual(selected, [self.pillar_path])

        with self.assertRaisesRegex(ValueError, "Unknown section.*12.*available: 2, 4"):
            discover_graph_files(self.directory, ["12"])

    def test_load_creates_schema_and_batches_idempotent_merges(self) -> None:
        driver, session, transaction = self.create_driver()

        summary = load_graph_files([self.overview_path, self.pillar_path], driver=driver, batch_size=1)

        self.assertEqual(summary.nodes_merged, 4)
        self.assertEqual(summary.relationships_merged, 3)
        self.assertEqual(summary.labels, ("Pillar", "Recommendation", "Section", "TableRow"))
        self.assertFalse(summary.cleaned)
        schema_queries = [call.args[0] for call in session.run.call_args_list]
        self.assertFalse(any("DETACH DELETE" in query for query in schema_queries))
        self.assertTrue(any("CREATE CONSTRAINT `archguard_kgnode_id_unique`" in query for query in schema_queries))
        self.assertTrue(any("CREATE FULLTEXT INDEX" in query for query in schema_queries))

        queries = [call.args[0] for call in transaction.run.call_args_list]
        self.assertEqual(sum("ON CREATE SET node.placeholder" in query for query in queries), 1)
        self.assertEqual(sum("MERGE (node:`KgNode` {id: item.id})" in query for query in queries), 4)
        self.assertEqual(sum("MERGE (source)-[relationship:" in query for query in queries), 3)
        self.assertTrue(any("SET node:`Recommendation`" in query for query in queries))

    def test_fill_only_nodes_do_not_overwrite_existing_data(self) -> None:
        driver, _, transaction = self.create_driver()

        load_graph_files([self.overview_path], driver=driver)

        pillar_query = next(
            call.args[0] for call in transaction.run.call_args_list if "SET node:`Pillar`" in call.args[0]
        )
        self.assertIn("CASE WHEN node.type IS NULL THEN item.properties ELSE {} END", pillar_query)

    def test_clean_deletes_data_and_drops_schema_before_loading(self) -> None:
        driver, session, transaction = self.create_driver()
        constraints = ["archguard_section_id_unique"]

        def run(query: str, **_: Any) -> Any:
            if query.startswith("SHOW CONSTRAINTS"):
                return [{"name": name} for name in constraints]
            if query.startswith("DROP CONSTRAINT"):
                constraints.clear()
            return MagicMock()

        session.run.side_effect = run
        order: List[str] = []
        session.run.side_effect = self._recording(order, session.run.side_effect)
        transaction.run.side_effect = self._recording(order, transaction.run.side_effect)

        summary = load_graph_files([self.pillar_path], driver=driver, clean=True)

        self.assertTrue(summary.cleaned)
        delete_index = next(i for i, query in enumerate(order) if "DETACH DELETE" in query)
        drop_index = next(i for i, query in enumerate(order) if "DROP CONSTRAINT `archguard_section_id_unique`" in query)
        merge_index = next(i for i, query in enumerate(order) if "MERGE (node:" in query)
        self.assertLess(delete_index, drop_index)
        self.assertLess(drop_index, merge_index)

    def test_legacy_constraints_without_clean_are_rejected(self) -> None:
        driver, session, _ = self.create_driver()
        session.run.side_effect = lambda query, **_: (
            [{"name": "archguard_section_id_unique"}] if query.startswith("SHOW CONSTRAINTS") else MagicMock()
        )
        with self.assertRaisesRegex(RuntimeError, "--clean"):
            load_graph_files([self.pillar_path], driver=driver)

    def test_invalid_file_prevents_clean_and_database_access(self) -> None:
        path = self.write_section("05", "5", [node("sec-5", "Pillar", "Security")],
                                  [relationship("sec-5", "missing-node", "HAS_SECTION")])
        driver, _, _ = self.create_driver()

        with self.assertRaises(ValueError):
            load_graph_files([self.pillar_path, path], driver=driver, clean=True)

        driver.session.assert_not_called()

    def test_rejects_invalid_batch_size(self) -> None:
        driver, _, _ = self.create_driver()
        for batch_size in (0, 1.5, True):
            with self.assertRaisesRegex(ValueError, "positive integer"):
                load_graph_files([self.pillar_path], driver=driver, batch_size=batch_size)
        driver.session.assert_not_called()

    def test_dry_run_never_connects_to_neo4j(self) -> None:
        with patch.object(neo4j_loader, "ensure_ready") as ensure_ready, \
                patch.object(neo4j_loader, "get_driver") as get_driver, \
                patch("builtins.print"):
            exit_code = neo4j_loader.main(["--input-dir", str(self.directory), "--clean", "--dry-run"])

        self.assertEqual(exit_code, 0)
        ensure_ready.assert_not_called()
        get_driver.assert_not_called()

    @staticmethod
    def _recording(order: List[str], side_effect):
        def run(query, *args, **parameters):
            order.append(query)
            return side_effect(query, *args, **parameters)
        return run


if __name__ == "__main__":
    unittest.main()
