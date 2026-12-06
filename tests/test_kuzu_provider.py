"""Unit tests for the embedded Kùzu graph criteria provider and hybrid backend."""

import dataclasses
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from archguard.config.settings import Settings
from archguard.graph.criteria import KuzuCriteriaProvider, Neo4jCypherCriteriaProvider
from archguard.scoring import registry
from archguard.scoring.profile import load_profile
from tests.helpers import CONFIG_DIR


class KuzuProviderTests(unittest.TestCase):
    temp_dir = None
    db_path = None

    @classmethod
    def setUpClass(cls) -> None:
        cls.checklist_profile = load_profile(CONFIG_DIR / "scoring/waf_checklist_v1.json")
        cls.pillar_profile = load_profile(CONFIG_DIR / "scoring/waf_pillar_v1.json")
        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.db_path = Path(cls.temp_dir.name) / "test_kuzu_db"

    @classmethod
    def tearDownClass(cls) -> None:
        if cls.temp_dir:
            cls.temp_dir.cleanup()

    def test_kuzu_loads_checklist_criteria(self) -> None:
        provider = KuzuCriteriaProvider(db_path=self.db_path)
        criteria = provider.load(self.checklist_profile, ["sec-4"])
        self.assertEqual(len(criteria), 25)
        for c in criteria:
            self.assertEqual(c.group_id, "sec-4")
            self.assertTrue(c.criterion_id.startswith("sec-4"))
            self.assertGreater(c.weight, 0.0)
            self.assertTrue(c.title)

    def test_kuzu_loads_pillar_criteria(self) -> None:
        provider = KuzuCriteriaProvider(db_path=self.db_path)
        criteria = provider.load(self.pillar_profile, ["sec-4", "sec-5"])
        self.assertEqual(len(criteria), 2)
        c4 = next(c for c in criteria if c.group_id == "sec-4")
        self.assertEqual(c4.title, "Well-Architected Framework: Operational excellence pillar")
        self.assertIn("Principles:", c4.text)
        self.assertGreater(len(c4.metadata.get("related", [])), 0)

    def test_kuzu_loads_perspective_criteria(self) -> None:
        provider = KuzuCriteriaProvider(db_path=self.db_path)
        criteria = provider.load(self.checklist_profile, ["sec-10"])
        self.assertGreater(len(criteria), 0)
        for c in criteria:
            self.assertEqual(c.group_id, "sec-10")

    def test_registry_hybrid_routing(self) -> None:
        base_settings = registry.settings

        # Explicit Kuzu
        kuzu_settings = dataclasses.replace(base_settings, graph_backend="kuzu")
        with patch.object(registry, "settings", kuzu_settings):
            prov = registry.create_criteria_provider("neo4j_cypher")
            self.assertIsInstance(prov, KuzuCriteriaProvider)

        # Explicit Neo4j
        neo4j_settings = dataclasses.replace(base_settings, graph_backend="neo4j")
        with patch.object(registry, "settings", neo4j_settings):
            prov = registry.create_criteria_provider("neo4j_cypher")
            self.assertIsInstance(prov, Neo4jCypherCriteriaProvider)

        # Auto fallback when Neo4j is not reachable
        auto_settings = dataclasses.replace(base_settings, graph_backend="auto")
        with patch.object(registry, "settings", auto_settings), \
             patch("archguard.scoring.registry.is_neo4j_reachable", return_value=False):
            prov = registry.create_criteria_provider("neo4j_cypher")
            self.assertIsInstance(prov, KuzuCriteriaProvider)

        # Auto picks Neo4j when reachable
        with patch.object(registry, "settings", auto_settings), \
             patch("archguard.scoring.registry.is_neo4j_reachable", return_value=True):
            prov = registry.create_criteria_provider("neo4j_cypher")
            self.assertIsInstance(prov, Neo4jCypherCriteriaProvider)


if __name__ == "__main__":
    unittest.main()
