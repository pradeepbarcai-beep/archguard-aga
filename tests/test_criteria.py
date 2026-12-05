"""Tests for loading criteria from Neo4j (mocked driver) and processed JSON."""

import json
import unittest
from unittest.mock import MagicMock

from archguard.graph.criteria import (
    Neo4jCypherCriteriaProvider,
    ProcessedJsonCriteriaProvider,
    criteria_version,
)
from archguard.scoring.profile import parse_profile
from tests.helpers import FIXTURES, TEST_PROFILE


def neo4j_profile():
    raw = json.loads(TEST_PROFILE.read_text(encoding="utf-8"))
    raw["criteria"]["provider"] = "neo4j_cypher"
    raw["criteria"]["query"] = "MATCH (s:Section) WHERE s.id IN $group_ids RETURN s"
    raw["criteria"]["options"] = {"enrich_from_processed_json": str(FIXTURES / "graphs" / "test_graph.json")}
    return parse_profile(raw)


def mock_driver(rows):
    """Build a driver mock whose execute_read runs the callback on fake records."""
    records = []
    for row in rows:
        record = MagicMock()
        record.data.return_value = row
        records.append(record)
    transaction = MagicMock()
    transaction.run.return_value = records
    session = MagicMock()
    session.execute_read.side_effect = lambda callback: callback(transaction)
    driver = MagicMock()
    driver.session.return_value.__enter__.return_value = session
    return driver, transaction


class Neo4jCypherCriteriaProviderTests(unittest.TestCase):
    def test_runs_profile_query_and_enriches_from_processed_json(self) -> None:
        driver, transaction = mock_driver(
            [
                {
                    "criterion_id": "sec-6",
                    "group_id": "sec-6",
                    "title": "Reliability pillar",
                    "source_refs": ["sec-6"],
                    "related": ["google-cloud-waf-reliability"],
                },
                {"criterion_id": "sec-5", "group_id": "sec-5", "title": "Security pillar"},
            ]
        )
        profile = neo4j_profile()
        criteria = Neo4jCypherCriteriaProvider(driver=driver).load(profile, ["sec-5", "sec-6"])

        query, = transaction.run.call_args.args
        self.assertEqual(query, profile.criteria.query)
        self.assertEqual(transaction.run.call_args.kwargs, {"group_ids": ["sec-5", "sec-6"]})
        # Results follow the requested group order.
        self.assertEqual([c.criterion_id for c in criteria], ["sec-5", "sec-6"])
        reliability = criteria[1]
        self.assertEqual(reliability.kind, "pillar")
        self.assertIn("reliable Google Cloud workloads", reliability.text)
        self.assertIn("google-cloud-waf-reliability", reliability.text)
        self.assertEqual(reliability.source_refs, ("sec-6",))

    def test_requires_query_and_mandatory_columns(self) -> None:
        raw = json.loads(TEST_PROFILE.read_text(encoding="utf-8"))
        raw["criteria"]["provider"] = "neo4j_cypher"
        with self.assertRaisesRegex(ValueError, "requires criteria.query"):
            Neo4jCypherCriteriaProvider(driver=MagicMock()).load(parse_profile(raw), ["sec-5"])

        driver, _ = mock_driver([{"group_id": "sec-5", "title": "x"}])
        with self.assertRaisesRegex(ValueError, "criterion_id"):
            Neo4jCypherCriteriaProvider(driver=driver).load(neo4j_profile(), ["sec-5"])

    def test_unknown_group_in_rows_is_rejected(self) -> None:
        driver, _ = mock_driver([{"criterion_id": "sec-99", "group_id": "sec-99", "title": "x"}])
        with self.assertRaisesRegex(ValueError, "Unknown criteria group"):
            Neo4jCypherCriteriaProvider(driver=driver).load(neo4j_profile(), ["sec-5"])


class ProcessedJsonCriteriaProviderTests(unittest.TestCase):
    def test_builds_one_criterion_per_group(self) -> None:
        profile = parse_profile(json.loads(TEST_PROFILE.read_text(encoding="utf-8")))
        criteria = ProcessedJsonCriteriaProvider().load(profile, ["sec-6", "sec-10"])
        self.assertEqual([c.criterion_id for c in criteria], ["sec-6", "sec-10"])
        self.assertEqual(criteria[1].kind, "perspective")
        self.assertIn("AI and ML", criteria[1].text)

    def test_criteria_version_changes_with_content(self) -> None:
        profile = parse_profile(json.loads(TEST_PROFILE.read_text(encoding="utf-8")))
        criteria = ProcessedJsonCriteriaProvider().load(profile, ["sec-5", "sec-6"])
        self.assertEqual(criteria_version(criteria), criteria_version(list(reversed(criteria))))
        self.assertNotEqual(criteria_version(criteria), criteria_version(criteria[:1]))


if __name__ == "__main__":
    unittest.main()
