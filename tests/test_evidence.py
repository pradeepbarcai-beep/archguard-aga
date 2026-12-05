"""Tests for evidence verification and the evidence policy."""

import unittest

from archguard.scoring.evidence import apply_evidence_policy, quote_in_document
from archguard.scoring.models import CriterionResult, Evidence
from archguard.scoring.profile import EvidencePolicy
from tests.helpers import simple_document


def result(level, *quotes):
    return CriterionResult(
        criterion_id="sec-5",
        group_id="sec-5",
        level=level,
        max_level=4,
        rationale="r",
        evidence=tuple(Evidence(quote=quote, section_id=section) for quote, section in quotes),
    )


class EvidencePolicyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.document = simple_document()
        self.policy = EvidencePolicy(require_verbatim_quote=True, cap_level_without_evidence=1)

    def test_keeps_verified_quotes_ignoring_case_and_punctuation(self) -> None:
        checked = apply_evidence_policy(
            self.document,
            result(3, ("all data uses encryption with CMEK keys", "security")),
            self.policy,
        )
        self.assertEqual(checked.level, 3)
        self.assertTrue(checked.evidence_verified)
        self.assertTrue(checked.evidence[0].verified)
        self.assertEqual(checked.evidence[0].section_id, "security")

    def test_drops_hallucinated_quotes_and_caps_level(self) -> None:
        checked = apply_evidence_policy(
            self.document,
            result(4, ("We use VPC Service Controls everywhere", "security")),
            self.policy,
        )
        self.assertEqual(checked.level, 1)
        self.assertEqual(checked.evidence, ())
        self.assertFalse(checked.evidence_verified)

    def test_blanks_unknown_section_ids_and_ignores_tiny_quotes(self) -> None:
        checked = apply_evidence_policy(
            self.document,
            result(3, ("automatic failover", "made-up-section"), ("CMEK", "security")),
            self.policy,
        )
        self.assertEqual(len(checked.evidence), 1)
        self.assertEqual(checked.evidence[0].section_id, "")

    def test_quote_in_document(self) -> None:
        document = simple_document()
        self.assertTrue(quote_in_document(document, "all data uses ENCRYPTION with CMEK keys"))
        self.assertFalse(quote_in_document(document, "Data is replicated to five regions."))
        self.assertFalse(quote_in_document(document, "CMEK"))

    def test_no_cap_when_quotes_not_required(self) -> None:
        checked = apply_evidence_policy(
            self.document,
            result(4),
            EvidencePolicy(require_verbatim_quote=False, cap_level_without_evidence=1),
        )
        self.assertEqual(checked.level, 4)


if __name__ == "__main__":
    unittest.main()
