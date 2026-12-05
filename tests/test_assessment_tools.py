"""Tests for the MCP-ready tool functions (offline test profile, no Gemini or Neo4j)."""

import inspect
import json
import typing
import unittest
from pathlib import Path
from unittest.mock import patch

from archguard.scoring import engine
from archguard.tools import assessment_tools as tools
from tests.helpers import CONFIG_DIR, FIXTURES, SAMPLES, SIMPLE_HTML, TEST_PROFILE


class AssessmentToolsTests(unittest.TestCase):
    def setUp(self) -> None:
        tools.reset()
        tools.configure(profile_directories=[FIXTURES], default_profile_path=TEST_PROFILE)
        self.addCleanup(tools.reset)
        self.document_id = tools.ingest_document(html=SIMPLE_HTML, source="simple.html")["document_id"]

    def test_ingest_requires_exactly_one_input(self) -> None:
        with self.assertRaisesRegex(ValueError, "exactly one"):
            tools.ingest_document()
        with self.assertRaisesRegex(ValueError, "exactly one"):
            tools.ingest_document(html="<h1>x</h1>", path="x.html")

    def test_ingest_by_path_is_restricted_to_document_root(self) -> None:
        from dataclasses import replace

        from archguard.ingestion import html_document

        restricted = replace(html_document.get_assessment_settings(), document_root=SAMPLES.parent.resolve())
        with patch.object(html_document, "get_assessment_settings", return_value=restricted):
            sample = SAMPLES / "gcp-retail-platform-waf-aligned.html"
            document = tools.ingest_document(path=str(sample))
            self.assertEqual(document["source"], str(sample))
            self.assertEqual(tools.ingest_document(path="samples/gcp-retail-platform-waf-aligned.html")["title"],
                             document["title"])
            with self.assertRaisesRegex(ValueError, "outside the allowed document root"):
                tools.ingest_document(path=str(TEST_PROFILE))

    def test_ingest_accepts_only_google_cloud_architectures(self) -> None:
        aws = SAMPLES / "aws-serverless-order-processing.html"
        with self.assertRaisesRegex(ValueError, "Only Google Cloud architectures can be assessed"):
            tools.ingest_document(path=str(aws))
        for path in sorted(SAMPLES.glob("gcp-*.html")):
            with self.subTest(sample=path.name):
                self.assertTrue(tools.ingest_document(path=str(path))["document_id"])

    def test_document_policy_can_be_disabled(self) -> None:
        import tempfile

        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        raw = json.loads((CONFIG_DIR / "guardrails.json").read_text(encoding="utf-8"))
        raw["document_policy"]["require_google_cloud"] = False
        policy_path = Path(directory.name) / "guardrails.json"
        policy_path.write_text(json.dumps(raw), encoding="utf-8")
        tools.configure(guardrails_path=policy_path)
        aws = SAMPLES / "aws-serverless-order-processing.html"
        self.assertTrue(tools.ingest_document(path=str(aws))["document_id"])

    def test_cli_exits_with_the_policy_message_for_other_clouds(self) -> None:
        import contextlib
        import io

        from archguard.scoring import cli

        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            exit_code = cli.main([str(SAMPLES / "aws-serverless-order-processing.html")])
        self.assertEqual(exit_code, 1)
        self.assertIn("Only Google Cloud architectures", errors.getvalue())

    def test_profiles_and_groups(self) -> None:
        profiles = tools.list_scoring_profiles()
        self.assertEqual([p["profile_id"] for p in profiles], ["test-profile"])
        self.assertTrue(profiles[0]["is_default"])
        groups = tools.list_criteria_groups()
        self.assertEqual([g["group_id"] for g in groups], ["sec-5", "sec-6", "sec-10"])
        self.assertFalse(groups[2]["included_in_overall"])
        with self.assertRaisesRegex(ValueError, "Unknown profile_id"):
            tools.list_criteria_groups("nope")

    def test_get_criteria(self) -> None:
        criteria = tools.get_criteria("sec-6")
        self.assertEqual(criteria["name"], "Reliability")
        self.assertEqual(criteria["criteria"][0]["criterion_id"], "sec-6")
        with self.assertRaisesRegex(ValueError, "Unknown criteria group"):
            tools.get_criteria("sec-99")

    def test_score_document_is_cached(self) -> None:
        with patch.object(engine, "assess", wraps=engine.assess) as spy:
            first = tools.score_document(self.document_id)
            second = tools.score_document(self.document_id)
            tools.suggest_improvements(self.document_id)
            tools.assess_group(self.document_id, "sec-5")
        self.assertEqual(spy.call_count, 1)
        self.assertEqual(first, second)
        self.assertEqual(first["profile_id"], "test-profile")
        self.assertNotIn("criterion_results", first)
        self.assertIn("criterion_results", tools.score_document(self.document_id, include_details=True))

    def test_assess_group_scores_optional_perspective_on_demand(self) -> None:
        result = tools.assess_group(self.document_id, "sec-10")
        self.assertEqual(result["group"]["group_id"], "sec-10")
        self.assertEqual(len(result["criterion_results"]), 1)

    def test_suggest_improvements_filters_and_limits(self) -> None:
        all_items = tools.suggest_improvements(self.document_id)
        self.assertTrue(all_items)
        only_reliability = tools.suggest_improvements(self.document_id, group_id="sec-6", max_items=1)
        self.assertEqual(len(only_reliability), 1)
        self.assertEqual(only_reliability[0]["group_id"], "sec-6")
        with self.assertRaisesRegex(ValueError, "positive integer"):
            tools.suggest_improvements(self.document_id, max_items=0)

    def test_unknown_document_id(self) -> None:
        with self.assertRaisesRegex(ValueError, "Ingest the document first"):
            tools.score_document("missing")

    def test_outputs_are_json_serializable(self) -> None:
        outputs = [
            tools.ingest_document(html=SIMPLE_HTML),
            tools.list_scoring_profiles(),
            tools.list_criteria_groups(),
            tools.get_criteria("sec-5"),
            tools.score_document(self.document_id, include_details=True),
            tools.assess_group(self.document_id, "sec-6"),
            tools.suggest_improvements(self.document_id),
        ]
        for output in outputs:
            json.dumps(output)

    def test_tool_functions_are_mcp_ready(self) -> None:
        """Every tool needs a docstring and type hints for all parameters and the return value."""
        allowed_origins = {None, list, dict, typing.Union}
        for function in tools.TOOL_FUNCTIONS:
            with self.subTest(function=function.__name__):
                self.assertTrue(inspect.getdoc(function))
                hints = typing.get_type_hints(function)
                self.assertIn("return", hints)
                for name in inspect.signature(function).parameters:
                    self.assertIn(name, hints)
                    self.assertIn(typing.get_origin(hints[name]), allowed_origins)


if __name__ == "__main__":
    unittest.main()
