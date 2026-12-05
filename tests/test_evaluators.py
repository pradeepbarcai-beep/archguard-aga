"""Tests for the evaluators. The Gemini calls are mocked: no API requests are made."""

import json
import threading
import unittest
from unittest.mock import patch

from archguard.graph.criteria import ProcessedJsonCriteriaProvider
from archguard.scoring import gemini_client
from archguard.scoring.evaluators import (
    HybridEvaluator,
    KeywordEvaluator,
    LlmRubricEvaluator,
    batch_criteria,
    build_system_instruction,
)
from archguard.scoring.llm_schemas import (
    BatchAssessmentOut,
    CriterionAssessmentOut,
    EvidenceOut,
    RecommendationOut,
)
from archguard.scoring.profile import parse_profile
from tests.helpers import TEST_PROFILE, sample_document, simple_document


def llm_profile(**evaluator_overrides):
    raw = json.loads(TEST_PROFILE.read_text(encoding="utf-8"))
    raw["evaluator"] = {"type": "llm_rubric", "model": "test-model", **evaluator_overrides}
    return parse_profile(raw)


class FakeGemini:
    """Records calls and returns a canned assessment per criterion in the prompt."""

    def __init__(self, levels):
        self.levels = levels
        self.calls = []
        self.lock = threading.Lock()

    def __call__(self, contents, schema, **kwargs):
        with self.lock:
            self.calls.append({"contents": contents, "schema": schema, **kwargs})
        prompt = contents[-1]
        assessments = [
            CriterionAssessmentOut(
                criterion_id=criterion_id,
                level=level,
                rationale=f"Assessed {criterion_id}.",
                evidence=[EvidenceOut(quote="All data uses encryption with CMEK keys.", section_id="security")],
                gaps=["Gap one"],
                recommendations=[RecommendationOut(title=f"Improve {criterion_id}", detail="Do it.", priority="high")],
            )
            for criterion_id, level in self.levels.items()
            if f'"criterion_id": "{criterion_id}"' in prompt
        ]
        return BatchAssessmentOut(assessments=assessments), {"prompt_tokens": 100, "output_tokens": 10}


class LlmRubricEvaluatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.document = simple_document()

    def criteria(self, profile, groups=("sec-5", "sec-6")):
        return ProcessedJsonCriteriaProvider().load(profile, list(groups))

    def test_one_call_per_group_with_document_first(self) -> None:
        profile = llm_profile(use_context_cache=False)
        fake = FakeGemini({"sec-5": 3, "sec-6": 2})
        output = LlmRubricEvaluator(generate=fake).evaluate(self.document, self.criteria(profile), profile)

        self.assertEqual(len(fake.calls), 2)
        for call in fake.calls:
            self.assertTrue(call["contents"][0].startswith("ARCHITECTURE DOCUMENT:"))
            self.assertIs(call["schema"], BatchAssessmentOut)
            self.assertEqual(call["model"], "test-model")
            self.assertEqual(call["temperature"], 0.0)
            self.assertIn("Rubric", call["system_instruction"])
        self.assertEqual([r.level for r in output.results], [3, 2])
        self.assertEqual(output.token_usage, {"prompt_tokens": 200, "output_tokens": 20})
        self.assertEqual(output.results[0].recommendations[0].title, "Improve sec-5")

    def test_uses_context_cache_for_multiple_batches(self) -> None:
        profile = llm_profile(use_context_cache=True)
        fake = FakeGemini({"sec-5": 3, "sec-6": 2})
        deleted = []
        evaluator = LlmRubricEvaluator(
            generate=fake, cache=lambda text, **kwargs: "cachedContents/abc", delete_cache=deleted.append
        )
        evaluator.evaluate(self.document, self.criteria(profile), profile)
        for call in fake.calls:
            # With a cache, only the criteria prompt is sent; the document is cached.
            self.assertEqual(len(call["contents"]), 1)
            self.assertEqual(call["cached_content"], "cachedContents/abc")
        self.assertEqual(deleted, ["cachedContents/abc"])

    def test_single_call_batch_mode(self) -> None:
        profile = llm_profile(batch="single_call")
        fake = FakeGemini({"sec-5": 1, "sec-6": 1})
        LlmRubricEvaluator(generate=fake, cache=lambda *a, **k: None).evaluate(
            self.document, self.criteria(profile), profile
        )
        self.assertEqual(len(fake.calls), 1)

    def test_clamps_levels_and_fills_missing_criteria(self) -> None:
        profile = llm_profile(use_context_cache=False)
        fake = FakeGemini({"sec-5": 9})  # Out of range, and sec-6 is never returned.
        output = LlmRubricEvaluator(generate=fake).evaluate(self.document, self.criteria(profile), profile)
        self.assertEqual(output.results[0].level, 4)
        self.assertEqual(output.results[1].level, 0)
        self.assertFalse(output.results[1].evidence_verified)

    def test_default_path_uses_gemini_client_module(self) -> None:
        profile = llm_profile(use_context_cache=False)
        fake = FakeGemini({"sec-5": 2, "sec-6": 2})
        with patch.object(gemini_client, "generate_structured", side_effect=fake) as mocked:
            LlmRubricEvaluator().evaluate(self.document, self.criteria(profile), profile)
        self.assertEqual(mocked.call_count, 2)

    def test_system_instruction_contains_rubric_levels(self) -> None:
        instruction = build_system_instruction(llm_profile())
        self.assertIn("0 = Not addressed", instruction)
        self.assertIn("4 = Exemplary", instruction)


class HybridEvaluatorTests(unittest.TestCase):
    def test_sends_only_relevant_sections(self) -> None:
        raw = json.loads(TEST_PROFILE.read_text(encoding="utf-8"))
        raw["evaluator"] = {"type": "hybrid", "model": "test-model", "options": {"top_k_sections": 1}}
        profile = parse_profile(raw)
        criteria = ProcessedJsonCriteriaProvider().load(profile, ["sec-6"])
        fake = FakeGemini({"sec-6": 2})
        HybridEvaluator(generate=fake).evaluate(simple_document(), criteria, profile)
        document_part = fake.calls[0]["contents"][0]
        self.assertIn("[reliability]", document_part)
        self.assertNotIn("[security]", document_part)


class KeywordEvaluatorTests(unittest.TestCase):
    def test_levels_follow_keyword_coverage(self) -> None:
        profile = parse_profile(json.loads(TEST_PROFILE.read_text(encoding="utf-8")))
        criteria = ProcessedJsonCriteriaProvider().load(profile, ["sec-5", "sec-6"])
        output = KeywordEvaluator().evaluate(simple_document(), criteria, profile)
        security, reliability = output.results
        # 3 of 4 security keywords (encryption, cmek, least privilege) -> 75% -> level 3.
        self.assertEqual(security.level, 3)
        self.assertIn("vpc service controls", security.gaps[0])
        # 2 of 4 reliability keywords (multi-region, failover) -> 50% -> level 2.
        self.assertEqual(reliability.level, 2)
        self.assertTrue(all(item.quote for item in security.evidence))
        self.assertIsNone(output.model)

    def test_aligned_sample_scores_above_partial_samples(self) -> None:
        profile = parse_profile(json.loads(TEST_PROFILE.read_text(encoding="utf-8")))
        criteria = ProcessedJsonCriteriaProvider().load(profile, ["sec-5", "sec-6"])
        aligned = KeywordEvaluator().evaluate(sample_document("gcp-retail-platform-waf-aligned.html"), criteria, profile)
        partial = KeywordEvaluator().evaluate(
            sample_document("gcp-analytics-pipeline-security-reliability-gaps.html"), criteria, profile
        )
        self.assertGreater(sum(r.level for r in aligned.results), sum(r.level for r in partial.results))


class BatchCriteriaTests(unittest.TestCase):
    def test_modes(self) -> None:
        profile = parse_profile(json.loads(TEST_PROFILE.read_text(encoding="utf-8")))
        criteria = ProcessedJsonCriteriaProvider().load(profile, ["sec-5", "sec-6"])
        self.assertEqual(len(batch_criteria(criteria, "per_group")), 2)
        self.assertEqual(len(batch_criteria(criteria, "per_criterion")), 2)
        self.assertEqual(len(batch_criteria(criteria, "single_call")), 1)


if __name__ == "__main__":
    unittest.main()
