"""Tests for scoring profile loading, inheritance, and validation."""

import copy
import json
import tempfile
import unittest
from pathlib import Path

from archguard.scoring.profile import load_profile, parse_profile
from tests.helpers import CONFIG_DIR, TEST_PROFILE


class ScoringProfileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.raw = json.loads(TEST_PROFILE.read_text(encoding="utf-8"))

    def test_loads_fixture_profile(self) -> None:
        profile = load_profile(TEST_PROFILE)
        self.assertEqual(profile.profile_id, "test-profile")
        self.assertEqual(profile.rubric.max_level, 4)
        self.assertEqual(profile.criteria.group("sec-5").weight, 2.0)
        self.assertTrue(profile.criteria.group("sec-10").optional)

    def test_shipped_profiles_are_valid(self) -> None:
        default = load_profile(CONFIG_DIR / "scoring/waf_pillar_v1.json")
        keyword = load_profile(CONFIG_DIR / "scoring/waf_pillar_keyword_v1.json")
        self.assertEqual(default.evaluator.type, "llm_rubric")
        self.assertEqual(keyword.evaluator.type, "keyword")
        # The keyword profile inherits groups and weights through "extends".
        self.assertEqual(
            [group.group_id for group in keyword.criteria.groups],
            [group.group_id for group in default.criteria.groups],
        )
        self.assertNotEqual(default.profile_hash, keyword.profile_hash)

    def test_profile_hash_is_stable_and_tracks_changes(self) -> None:
        first = parse_profile(copy.deepcopy(self.raw))
        second = parse_profile(copy.deepcopy(self.raw))
        self.assertEqual(first.profile_hash, second.profile_hash)
        self.raw["criteria"]["groups"]["sec-6"]["weight"] = 3
        self.assertNotEqual(first.profile_hash, parse_profile(self.raw).profile_hash)

    def test_extends_deep_merges_parent(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory) / "base.json"
            child = Path(directory) / "child.json"
            base.write_text(json.dumps(self.raw), encoding="utf-8")
            child.write_text(
                json.dumps({"extends": "base.json", "profile_id": "child", "evaluator": {"type": "hybrid"}}),
                encoding="utf-8",
            )
            profile = load_profile(child)
        self.assertEqual(profile.profile_id, "child")
        self.assertEqual(profile.evaluator.type, "hybrid")
        # Nested keys not overridden are inherited.
        self.assertEqual(profile.evaluator.model, "test-model")

    def test_rejects_circular_extends(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "loop.json"
            path.write_text(json.dumps({"extends": "loop.json"}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "circular"):
                load_profile(path)

    def test_rejects_invalid_values(self) -> None:
        cases = {
            "unknown evaluator": (("evaluator", "type"), "magic", "not registered"),
            "unknown provider": (("criteria", "provider"), "nowhere", "not registered"),
            "unknown aggregator": (("aggregation", "group_to_overall"), "median", "not registered"),
            "bad batch": (("evaluator", "batch"), "per_page", "batch must be one of"),
            "bad cap": (("evidence_policy", "cap_level_without_evidence"), 9, "between 0 and 4"),
            "bad max_total": (("recommendations", "max_total"), 0, "positive integer"),
        }
        for name, ((section, key), value, message) in cases.items():
            with self.subTest(name):
                raw = copy.deepcopy(self.raw)
                raw[section][key] = value
                with self.assertRaisesRegex(ValueError, message):
                    parse_profile(raw)

    def test_rejects_non_contiguous_rubric(self) -> None:
        self.raw["rubric"]["levels"][2]["value"] = 5
        with self.assertRaisesRegex(ValueError, "contiguous"):
            parse_profile(self.raw)

    def test_rejects_negative_group_weight(self) -> None:
        self.raw["criteria"]["groups"]["sec-5"]["weight"] = -1
        with self.assertRaisesRegex(ValueError, "non-negative"):
            parse_profile(self.raw)

    def test_rubric_label_for_rounds_to_nearest_level(self) -> None:
        rubric = parse_profile(self.raw).rubric
        self.assertEqual(rubric.label_for(0), "Not addressed")
        self.assertEqual(rubric.label_for(2.6), "Addressed")


if __name__ == "__main__":
    unittest.main()
