"""End-to-end engine tests (offline: processed JSON criteria, mocked or keyword evaluators)."""

import json
import unittest
from unittest.mock import patch

from archguard.graph.criteria import ProcessedJsonCriteriaProvider
from archguard.scoring import recommendations as recommendations_module
from archguard.scoring.engine import assess, resolve_group_ids
from archguard.scoring.llm_schemas import ImprovementPlanOut
from archguard.scoring.models import CriterionResult, EvaluationOutput, Evidence, Recommendation
from archguard.scoring.profile import parse_profile
from tests.helpers import TEST_PROFILE, load_test_profile, sample_document, simple_document


class StubEvaluator:
    """Returns fixed levels and quotes, standing in for the LLM evaluator."""

    def __init__(self, levels, quote="All data uses encryption with CMEK keys."):
        self.levels = levels
        self.quote = quote

    def evaluate(self, document, criteria, profile):
        return EvaluationOutput(
            results=tuple(
                CriterionResult(
                    criterion_id=criterion.criterion_id,
                    group_id=criterion.group_id,
                    level=self.levels[criterion.criterion_id],
                    max_level=profile.rubric.max_level,
                    rationale="stub",
                    evidence=(Evidence(quote=self.quote, section_id="security"),),
                    recommendations=(
                        Recommendation(criterion.group_id, criterion.criterion_id, f"Fix {criterion.group_id}", "d", "high"),
                    ),
                )
                for criterion in criteria
            ),
            model="stub-model",
            token_usage={"total_tokens": 5},
        )


class EngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.profile = load_test_profile()
        self.provider = ProcessedJsonCriteriaProvider()

    def test_weighted_overall_score_from_group_scores(self) -> None:
        report = assess(
            simple_document(), self.profile, provider=self.provider,
            evaluator=StubEvaluator({"sec-5": 4, "sec-6": 2}),
        )
        scores = {group.group_id: group.score for group in report.group_scores}
        self.assertEqual(scores, {"sec-5": 100.0, "sec-6": 50.0})
        # Security has weight 2: (100 * 2 + 50 * 1) / 3 = 83.3.
        self.assertEqual(report.overall_score, 83.3)
        self.assertEqual(report.model, "stub-model")
        self.assertEqual(report.token_usage, {"total_tokens": 5})
        self.assertTrue(report.graph_version)

    def test_evidence_policy_caps_unverified_levels(self) -> None:
        report = assess(
            simple_document(), self.profile, provider=self.provider,
            evaluator=StubEvaluator({"sec-5": 4, "sec-6": 4}, quote="Invented quote not in the document"),
        )
        self.assertEqual({group.score for group in report.group_scores}, {25.0})

    def test_changing_only_the_profile_changes_the_score(self) -> None:
        evaluator = StubEvaluator({"sec-5": 4, "sec-6": 2})
        raw = json.loads(TEST_PROFILE.read_text(encoding="utf-8"))
        raw["criteria"]["groups"]["sec-5"]["weight"] = 1
        equal_weights = parse_profile(raw)
        raw["aggregation"]["group_to_overall"] = "min_gate"
        raw["aggregation"]["options"] = {"gate_margin": 10}
        gated = parse_profile(raw)

        default = assess(simple_document(), self.profile, provider=self.provider, evaluator=evaluator)
        equal = assess(simple_document(), equal_weights, provider=self.provider, evaluator=evaluator)
        gate = assess(simple_document(), gated, provider=self.provider, evaluator=evaluator)
        self.assertEqual((default.overall_score, equal.overall_score, gate.overall_score), (83.3, 75.0, 60.0))
        self.assertNotEqual(default.profile_hash, equal.profile_hash)

    def test_optional_groups_are_excluded_by_default_and_can_be_requested(self) -> None:
        self.assertEqual(resolve_group_ids(self.profile), ["sec-5", "sec-6"])
        report = assess(
            simple_document(), self.profile, groups=["sec-10"], provider=self.provider,
            evaluator=StubEvaluator({"sec-10": 2}),
        )
        self.assertEqual(len(report.group_scores), 1)
        self.assertFalse(report.group_scores[0].included_in_overall)
        # With only a perspective requested, the overall falls back to that group.
        self.assertEqual(report.overall_score, 50.0)
        with self.assertRaisesRegex(ValueError, "Unknown group"):
            resolve_group_ids(self.profile, ["sec-99"])

    def test_recommendations_are_ranked_and_limited(self) -> None:
        report = assess(
            simple_document(), self.profile, provider=self.provider,
            evaluator=StubEvaluator({"sec-5": 3, "sec-6": 1}),
        )
        # sec-6 has the larger gap, so its suggestion ranks first.
        self.assertEqual([item.group_id for item in report.recommendations], ["sec-6", "sec-5"])
        self.assertGreater(report.recommendations[0].rank_score, report.recommendations[1].rank_score)

    def test_keyword_profile_ranks_samples_sensibly(self) -> None:
        scores = {
            name: assess(sample_document(name), self.profile, provider=self.provider).overall_score
            for name in (
                "gcp-retail-platform-waf-aligned.html",
                "gcp-analytics-pipeline-security-reliability-gaps.html",
            )
        }
        self.assertGreater(scores["gcp-retail-platform-waf-aligned.html"],
                           scores["gcp-analytics-pipeline-security-reliability-gaps.html"])

    def test_improvement_plan_synthesis_is_optional_and_mocked(self) -> None:
        raw = json.loads(TEST_PROFILE.read_text(encoding="utf-8"))
        raw["recommendations"]["synthesize_plan"] = True
        profile = parse_profile(raw)
        plan = ImprovementPlanOut(summary="Summary.", steps=["Step A", "Step B"])
        with patch.object(
            recommendations_module.gemini_client, "generate_structured", return_value=(plan, {"total_tokens": 7})
        ) as mocked:
            report = assess(
                simple_document(), profile, provider=self.provider,
                evaluator=StubEvaluator({"sec-5": 2, "sec-6": 2}), synthesis_model="pro-model",
            )
        self.assertEqual(mocked.call_args.kwargs["model"], "pro-model")
        self.assertEqual(report.improvement_plan, "Summary.\n\n1. Step A\n2. Step B")
        self.assertEqual(report.token_usage["total_tokens"], 12)

    def test_report_is_json_serializable(self) -> None:
        report = assess(simple_document(), self.profile, provider=self.provider)
        json.dumps(report.to_dict())


if __name__ == "__main__":
    unittest.main()
