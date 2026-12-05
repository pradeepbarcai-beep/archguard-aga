"""Tests for the guardrail policy and the Google Cloud document check (no LLM, no Neo4j)."""

import json
import unittest
from pathlib import Path

from archguard.guardrails import check_google_cloud_document, load_guardrails, parse_guardrails
from archguard.ingestion.html_document import parse_html
from tests.helpers import CONFIG_DIR, SAMPLES, sample_document

POLICY_PATH = CONFIG_DIR / "guardrails.json"


def raw_policy() -> dict:
    return json.loads(POLICY_PATH.read_text(encoding="utf-8"))


def document(text: str):
    return parse_html(f"<h1>Design</h1><h2>Overview</h2><p>{text}</p>", source="doc.html")


class GuardrailPolicyTests(unittest.TestCase):
    def test_shipped_policy_parses(self) -> None:
        policy = load_guardrails(POLICY_PATH)
        self.assertTrue(policy.topic_guard.enabled)
        self.assertEqual(policy.topic_guard.model, "gemini-3.1-flash-lite")
        self.assertEqual(policy.topic_guard.thinking_budget, 0)
        self.assertEqual(policy.topic_guard.timeout_seconds, 15.0)
        raw = raw_policy()
        del raw["topic_guard"]["timeout_seconds"], raw["topic_guard"]["thinking_budget"]
        defaults = parse_guardrails(raw).topic_guard
        self.assertEqual((defaults.timeout_seconds, defaults.thinking_budget), (15.0, None))
        self.assertIn("software solution architecture", policy.topic_guard.refusal)
        self.assertTrue(policy.document_policy.require_google_cloud)
        self.assertEqual(policy.document_policy.min_google_cloud_mentions, 2)

    def test_invalid_policies_are_rejected(self) -> None:
        cases = [
            (lambda raw: raw.pop("topic_guard"), "topic_guard must be an object"),
            (lambda raw: raw["topic_guard"].update(refusal=""), "refusal must be a non-empty string"),
            (lambda raw: raw["topic_guard"].update(model=""), "model must be null"),
            (lambda raw: raw["topic_guard"].update(timeout_seconds=0), "timeout_seconds must be a positive"),
            (lambda raw: raw["topic_guard"].update(timeout_seconds="15"), "timeout_seconds must be a positive"),
            (lambda raw: raw["topic_guard"].update(thinking_budget=-1), "thinking_budget must be null"),
            (lambda raw: raw["document_policy"].update(min_google_cloud_mentions=0), "positive integer"),
            (lambda raw: raw["document_policy"].update(google_cloud_markers=[]), "non-empty list"),
        ]
        for mutate, message in cases:
            with self.subTest(message=message):
                raw = raw_policy()
                mutate(raw)
                with self.assertRaisesRegex(ValueError, message):
                    parse_guardrails(raw)
        with self.assertRaisesRegex(ValueError, "Could not read"):
            load_guardrails(Path("/nonexistent/guardrails.json"))


class GoogleCloudDocumentCheckTests(unittest.TestCase):
    def setUp(self) -> None:
        self.policy = load_guardrails(POLICY_PATH).document_policy

    def test_google_cloud_samples_are_accepted(self) -> None:
        for path in sorted(SAMPLES.glob("*.html")):
            if path.name.startswith("aws-"):
                continue
            with self.subTest(sample=path.name):
                self.assertTrue(check_google_cloud_document(sample_document(path.name), self.policy).accepted)

    def test_aws_sample_is_rejected_with_the_detected_providers(self) -> None:
        check = check_google_cloud_document(sample_document("aws-serverless-order-processing.html"), self.policy)
        self.assertFalse(check.accepted)
        self.assertIn("AWS Lambda", check.other_cloud_mentions)
        self.assertIn("Only Google Cloud architectures can be assessed", check.reason)
        self.assertIn("DynamoDB", check.reason)

    def test_threshold_and_multi_cloud_dominance(self) -> None:
        self.assertFalse(check_google_cloud_document(document("We use BigQuery for reports."), self.policy).accepted)
        self.assertTrue(check_google_cloud_document(document("Cloud Run services write to BigQuery."), self.policy).accepted)
        mixed = "Cloud Run and BigQuery on Google Cloud; backups are copied to Amazon S3."
        self.assertTrue(check_google_cloud_document(document(mixed), self.policy).accepted)
        mostly_aws = "Cloud Run and BigQuery for analytics; the core runs on AWS Lambda, DynamoDB, Amazon S3 and CloudFront."
        self.assertFalse(check_google_cloud_document(document(mostly_aws), self.policy).accepted)

    def test_markers_match_whole_words_only(self) -> None:
        check = check_google_cloud_document(
            document("The laws and drawstrings of Cloud Run and BigQuery projects."), self.policy
        )
        self.assertEqual(check.other_cloud_mentions, ())
        self.assertEqual(check.google_cloud_mentions, ("Cloud Run", "BigQuery"))
        self.assertIn("Pub/Sub", check_google_cloud_document(
            document("Events flow through Pub/Sub into Cloud Run."), self.policy).google_cloud_mentions)


if __name__ == "__main__":
    unittest.main()
