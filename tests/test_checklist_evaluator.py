"""Tests for the graph checklist evaluator and profile. Gemini is mocked; no Neo4j."""

import json
import threading
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from archguard.graph.criteria import Neo4jCypherCriteriaProvider
from archguard.scoring import registry
from archguard.scoring.engine import assess
from archguard.scoring.evaluators import (
    GraphChecklistEvaluator,
    build_checklist_instruction,
    build_checklist_prompt,
)
from archguard.scoring.llm_schemas import ChecklistFindingOut, ChecklistOut
from archguard.scoring.models import AssessmentReport, Criterion, CriterionResult, GroupScore
from archguard.scoring.profile import load_profile, parse_profile
from archguard.tools.assessment_tools import _report_to_dict
from tests.helpers import CONFIG_DIR, TEST_PROFILE, simple_document


QUOTE = "All data uses encryption with CMEK keys."


def checklist_profile(batch: str = "single_call"):
    raw = json.loads(TEST_PROFILE.read_text(encoding="utf-8"))
    raw["rubric"] = {"levels": [
        {"value": 0, "label": "Not addressed"},
        {"value": 1, "label": "Mentioned"},
        {"value": 2, "label": "Partially implemented"},
        {"value": 3, "label": "Implemented"},
    ]}
    raw["evaluator"] = {"type": "graph_checklist", "model": "test-model", "batch": batch}
    raw["evidence_policy"] = {"require_verbatim_quote": True, "cap_level_without_evidence": 0}
    return parse_profile(raw)


def checklist_criteria():
    def item(criterion_id, group_id, subgroup, weight):
        return Criterion(
            criterion_id=criterion_id, group_id=group_id, kind="pillar", title=f"Item {criterion_id}",
            text=f"Summary of {criterion_id}. Products: Cloud KMS.", weight=weight,
            source_refs=(criterion_id,), subgroup=subgroup,
        )
    return [
        item("sec-5.6.1.1", "sec-5", "Implement security by design", 1.0),
        item("sec-5.7.1.1", "sec-5", "Implement zero trust", 0.5),
        item("sec-5.7.1.2", "sec-5", "Implement zero trust", 0.5),
        item("sec-6.8.2.1", "sec-6", "Build highly available systems", 1.0),
    ]


class FakeGemini:
    def __init__(self, findings):
        self.findings = findings
        self.calls = []
        self.lock = threading.Lock()

    def __call__(self, contents, schema, **kwargs):
        with self.lock:
            self.calls.append({"contents": contents, "schema": schema, **kwargs})
        prompt = contents[-1]
        findings = [finding for finding in self.findings if f"[{finding.item_id}]" in prompt
                    or not finding.item_id.startswith("sec-")]
        return ChecklistOut(findings=findings), {"prompt_tokens": 100, "output_tokens": 10}


def finding(item_id, level, quote=QUOTE, section_id="security"):
    return ChecklistFindingOut(item_id=item_id, level=level, quote=quote, section_id=section_id)


class GraphChecklistEvaluatorTests(unittest.TestCase):
    def test_single_call_maps_sparse_findings(self) -> None:
        profile = checklist_profile()
        fake = FakeGemini([
            finding("sec-5.6.1.1", 3),
            finding("sec-5.7.1.1", 9),  # Out of range, clamped to 3.
            finding("unknown-item", 2),  # Not in the checklist, ignored.
        ])
        output = GraphChecklistEvaluator(generate=fake).evaluate(simple_document(), checklist_criteria(), profile)

        self.assertEqual(len(fake.calls), 1)
        call = fake.calls[0]
        self.assertTrue(call["contents"][0].startswith("ARCHITECTURE DOCUMENT:"))
        self.assertIs(call["schema"], ChecklistOut)
        self.assertEqual(call["model"], "test-model")
        self.assertNotIn("cached_content", call)
        self.assertEqual([result.level for result in output.results], [3, 3, 0, 0])
        self.assertEqual(output.token_usage, {"prompt_tokens": 100, "output_tokens": 10})
        self.assertEqual(output.model, "test-model")

    def test_per_group_batch_makes_one_call_per_group(self) -> None:
        fake = FakeGemini([])
        GraphChecklistEvaluator(generate=fake).evaluate(
            simple_document(), checklist_criteria(), checklist_profile(batch="per_group")
        )
        self.assertEqual(len(fake.calls), 2)

    def test_rationale_gaps_and_recommendations_come_from_the_graph_item(self) -> None:
        fake = FakeGemini([finding("sec-5.6.1.1", 3), finding("sec-5.7.1.1", 2)])
        met, partial, missing, _ = GraphChecklistEvaluator(generate=fake).evaluate(
            simple_document(), checklist_criteria(), checklist_profile()
        ).results

        self.assertEqual(met.rationale, f'Implemented: "{QUOTE}"')
        self.assertEqual((met.gaps, met.recommendations), ((), ()))
        self.assertEqual(met.evidence[0].quote, QUOTE)
        self.assertEqual((met.title, met.subgroup), ("Item sec-5.6.1.1", "Implement security by design"))

        self.assertEqual(partial.gaps, ("Item sec-5.7.1.1 (sec-5.7.1.1) is only partially implemented.",))
        self.assertEqual(partial.recommendations[0].priority, "medium")

        self.assertEqual(missing.rationale, "No evidence in the document.")
        self.assertEqual(missing.evidence, ())
        self.assertEqual(missing.gaps, ("Item sec-5.7.1.2 (sec-5.7.1.2) is not evidenced in the document.",))
        recommendation, = missing.recommendations
        self.assertEqual(recommendation.criterion_id, "sec-5.7.1.2")
        self.assertEqual(recommendation.title, "Item sec-5.7.1.2")
        self.assertEqual(recommendation.detail, "Summary of sec-5.7.1.2. Products: Cloud KMS.")
        self.assertEqual(recommendation.priority, "high")

    def test_instruction_is_static_and_prompt_lists_items_by_subgroup(self) -> None:
        profile = checklist_profile()
        instruction = build_checklist_instruction(profile)
        self.assertEqual(instruction, build_checklist_instruction(checklist_profile()))
        self.assertIn("3 = Implemented", instruction)
        self.assertIn("at most 'Partially implemented'", instruction)

        prompt = build_checklist_prompt(checklist_criteria(), profile)
        self.assertIn("## Security (sec-5)", prompt)
        self.assertEqual(prompt.count("### Implement zero trust"), 1)
        self.assertIn("- [sec-6.8.2.1] Item sec-6.8.2.1: Summary of sec-6.8.2.1. Products: Cloud KMS.", prompt)

    def test_engine_caps_unverified_quotes_and_weights_principles_equally(self) -> None:
        profile = checklist_profile()
        fake = FakeGemini([
            finding("sec-5.6.1.1", 3),
            finding("sec-6.8.2.1", 3, quote="This sentence is not in the document at all."),
        ])
        report = assess(simple_document(), profile, criteria=checklist_criteria(),
                        evaluator=GraphChecklistEvaluator(generate=fake))

        scores = {group.group_id: group.score for group in report.group_scores}
        # Security: the one-item principle is met (weight 1.0); the two zero-trust items are not (0.5 + 0.5).
        self.assertEqual(scores["sec-5"], 50.0)
        # Reliability: the quote is not in the document, so the evidence policy caps the item to 0.
        self.assertEqual(scores["sec-6"], 0.0)
        self.assertIn("sec-5.7.1.2", [item.criterion_id for item in report.recommendations])


class RankingOrderTests(unittest.TestCase):
    def test_equal_rank_recommendations_keep_toc_order(self) -> None:
        from archguard.scoring.recommendations import rank_recommendations
        from archguard.scoring.models import Recommendation

        results = [
            CriterionResult(criterion_id=item, group_id="sec-5", level=0, max_level=3, rationale="r",
                            recommendations=(Recommendation("sec-5", item, f"Title {index}", "d", "high"),))
            for index, item in enumerate(["sec-5.10.1.1", "sec-5.6.1.1", "sec-5.7.1.1"])
        ]
        ranked = rank_recommendations(results, checklist_profile())
        self.assertEqual([item.criterion_id for item in ranked], ["sec-5.6.1.1", "sec-5.7.1.1"])


class ChecklistProfileTests(unittest.TestCase):
    def test_shipped_profile_extends_default_and_uses_registered_evaluator(self) -> None:
        profile = load_profile(CONFIG_DIR / "scoring/waf_checklist_v1.json")
        self.assertEqual(profile.profile_id, "waf-checklist-v1")
        self.assertEqual((profile.evaluator.type, profile.evaluator.batch), ("graph_checklist", "single_call"))
        self.assertEqual(profile.rubric.max_level, 3)
        self.assertEqual(profile.evidence_policy.cap_level_without_evidence, 0)
        self.assertEqual([group.group_id for group in profile.criteria.groups][:2], ["sec-4", "sec-5"])
        self.assertIn("AS subgroup", profile.criteria.query)
        self.assertIsInstance(registry.create_evaluator("graph_checklist"), GraphChecklistEvaluator)

    def test_query_rows_carry_subgroup_and_weight(self) -> None:
        record = MagicMock()
        record.data.return_value = {
            "criterion_id": "sec-5.7.1.1", "group_id": "sec-5", "title": "Item", "text": "Summary.",
            "weight": 0.5, "source_refs": ["sec-5.7.1.1", "sec-5.7"], "subgroup": "Implement zero trust",
        }
        transaction = MagicMock()
        transaction.run.return_value = [record]
        session = MagicMock()
        session.execute_read.side_effect = lambda callback: callback(transaction)
        driver = MagicMock()
        driver.session.return_value.__enter__.return_value = session

        criterion, = Neo4jCypherCriteriaProvider(driver=driver).load(checklist_profile_with_query(), ["sec-5"])
        self.assertEqual((criterion.subgroup, criterion.weight), ("Implement zero trust", 0.5))


def checklist_profile_with_query():
    raw = json.loads(TEST_PROFILE.read_text(encoding="utf-8"))
    raw["criteria"]["provider"] = "neo4j_cypher"
    raw["criteria"]["query"] = "RETURN 1"
    return parse_profile(raw)


class ReportSubgroupTests(unittest.TestCase):
    def report(self, results):
        return AssessmentReport(
            document_id="doc", title="Doc", profile_id="p", profile_hash="h", graph_version="g",
            evaluator="graph_checklist", model="m", overall_score=50.0,
            group_scores=(GroupScore("sec-5", "Security", "pillar", 50.0, "Mentioned", 1.0, len(results), True),),
            criterion_results=tuple(results), recommendations=(), created_at="now",
        )

    def result(self, criterion_id, level, subgroup, gap="Same gap."):
        return CriterionResult(criterion_id=criterion_id, group_id="sec-5", level=level, max_level=3,
                               rationale="r", gaps=(gap,), subgroup=subgroup)

    def test_subgroups_replace_joined_rationale_and_gaps_are_deduplicated(self) -> None:
        data = _report_to_dict(self.report([
            self.result("a", 3, "Zero trust"), self.result("b", 0, "Zero trust"),
            self.result("c", 0, "Security by design", gap="Other gap."),
        ]), include_details=False)
        group, = data["group_scores"]
        self.assertNotIn("rationale", group)
        self.assertEqual(group["subgroups"], [
            {"name": "Zero trust", "evidenced": 1, "total": 2, "score": 50.0},
            {"name": "Security by design", "evidenced": 0, "total": 1, "score": 0.0},
        ])
        self.assertEqual(group["gaps"], ["Same gap.", "Other gap."])

    def test_single_criterion_groups_keep_rationale(self) -> None:
        data = _report_to_dict(self.report([self.result("sec-5", 2, "")]), include_details=False)
        group, = data["group_scores"]
        self.assertEqual(group["rationale"], "r")
        self.assertNotIn("subgroups", group)


class StubChecklistProvider:
    def load(self, profile, group_ids):
        return [criterion for criterion in checklist_criteria() if criterion.group_id in group_ids]


class AssessGroupCompactTests(unittest.TestCase):
    def setUp(self) -> None:
        import tempfile
        from unittest.mock import patch

        from archguard.scoring import gemini_client
        from archguard.tools import assessment_tools as tools
        from tests.helpers import SIMPLE_HTML

        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        raw = json.loads(TEST_PROFILE.read_text(encoding="utf-8"))
        raw.update(profile_id="checklist-test", rubric={"levels": [
            {"value": 0, "label": "Not addressed"}, {"value": 1, "label": "Mentioned"},
            {"value": 2, "label": "Partially implemented"}, {"value": 3, "label": "Implemented"},
        ]}, evaluator={"type": "graph_checklist", "model": "test-model", "batch": "single_call"},
            evidence_policy={"require_verbatim_quote": True, "cap_level_without_evidence": 0})
        profile_path = Path(directory.name) / "checklist.json"
        profile_path.write_text(json.dumps(raw), encoding="utf-8")

        tools.reset()
        tools.configure(profile_directories=[profile_path.parent], default_profile_path=profile_path,
                        providers={"processed_json": StubChecklistProvider()})
        self.addCleanup(tools.reset)
        patcher = patch.object(gemini_client, "generate_structured", side_effect=FakeGemini([finding("sec-5.6.1.1", 3)]))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.tools = tools
        self.document_id = tools.ingest_document(html=SIMPLE_HTML)["document_id"]

    def test_checklist_group_details_are_compact(self) -> None:
        result = self.tools.assess_group(self.document_id, "sec-5")
        self.assertNotIn("criterion_results", result)
        self.assertEqual(result["subgroups"][0], {"name": "Implement security by design", "evidenced": 1,
                                                  "total": 1, "score": 100.0})
        self.assertEqual(result["evidenced"], [{
            "criterion_id": "sec-5.6.1.1", "title": "Item sec-5.6.1.1", "subgroup": "Implement security by design",
            "level": 3, "quote": QUOTE, "section_id": "security",
        }])
        self.assertEqual([item["criterion_id"] for item in result["not_evidenced"]], ["sec-5.7.1.1", "sec-5.7.1.2"])
        self.assertTrue(result["recommendations"])
        json.dumps(result)


if __name__ == "__main__":
    unittest.main()
