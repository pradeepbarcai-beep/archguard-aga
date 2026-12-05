"""Tests for the Gemini client: JSON and structured modes, streaming, and retries (the API is mocked)."""

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
from google.genai import errors, types
from pydantic import BaseModel

from archguard.config.settings import LLMSettings
from archguard.scoring import gemini_client


def settings(**overrides) -> LLMSettings:
    values = dict(use_vertexai=False, api_key="test-key", max_attempts=3, retry_delay_seconds=1,
                  max_retry_delay_seconds=10, timeout_seconds=30, streaming=False)
    return LLMSettings(**{**values, **overrides})


def usage_metadata(total: int = 5) -> SimpleNamespace:
    return SimpleNamespace(prompt_token_count=3, candidates_token_count=total - 3,
                           cached_content_token_count=0, total_token_count=total)


def fake_response(text: str, finish_reason=types.FinishReason.STOP, parsed=None) -> SimpleNamespace:
    return SimpleNamespace(
        text=text,
        parsed=parsed,
        candidates=[SimpleNamespace(finish_reason=finish_reason)],
        usage_metadata=usage_metadata(),
    )


def chunk(text, finish_reason=None, usage=None) -> SimpleNamespace:
    candidates = [SimpleNamespace(finish_reason=finish_reason)] if finish_reason else []
    return SimpleNamespace(text=text, candidates=candidates, usage_metadata=usage)


def stream(*chunks, error=None):
    def generator():
        yield from chunks
        if error is not None:
            raise error
    return generator()


def server_error(code: int, details=None) -> errors.APIError:
    error_class = errors.ServerError if code >= 500 else errors.ClientError
    return error_class(code, {"error": {"code": code, "message": "high demand", "status": "UNAVAILABLE",
                                        **({"details": details} if details else {})}})


class Answer(BaseModel):
    value: int


class ClientTestCase(unittest.TestCase):
    streaming = False

    def setUp(self) -> None:
        self.client = MagicMock()
        self.sleep = patch.object(gemini_client.time, "sleep").start()
        patch.object(gemini_client, "get_client", return_value=self.client).start()
        patch.object(gemini_client, "get_llm_settings", return_value=settings(streaming=self.streaming)).start()
        self.addCleanup(patch.stopall)


class GenerateJsonTests(ClientTestCase):
    def call(self, response: SimpleNamespace):
        self.client.models.generate_content.return_value = response
        result = gemini_client.generate_json("prompt", model="m", system_instruction="sys", max_output_tokens=100)
        return result, self.client.models.generate_content.call_args.kwargs["config"]

    def test_returns_decoded_json_and_usage(self) -> None:
        (payload, usage), config = self.call(fake_response('{"nodes": []}'))
        self.assertEqual(payload, {"nodes": []})
        self.assertEqual(usage["total_tokens"], 5)
        self.assertEqual(config.response_mime_type, "application/json")
        self.assertIsNone(config.response_schema)
        self.assertEqual(config.max_output_tokens, 100)
        self.assertEqual(config.system_instruction, "sys")
        self.client.models.generate_content_stream.assert_not_called()

    def test_truncated_response_raises(self) -> None:
        with self.assertRaisesRegex(ValueError, "truncated"):
            self.call(fake_response('{"nodes": [', types.FinishReason.MAX_TOKENS))

    def test_passes_retry_policy_to_the_retry_loop(self) -> None:
        self.client.models.generate_content.side_effect = server_error(503)
        policy = gemini_client.RetryPolicy(max_attempts=2, base_delay_seconds=0, max_delay_seconds=0)
        with self.assertRaises(gemini_client.GeminiUnavailableError):
            gemini_client.generate_json("prompt", model="m", retry_policy=policy)
        self.assertEqual(self.client.models.generate_content.call_count, 2)

    def test_default_retry_policy_comes_from_settings(self) -> None:
        self.client.models.generate_content.side_effect = server_error(503)
        with self.assertRaises(gemini_client.GeminiUnavailableError):
            gemini_client.generate_json("prompt", model="m")
        self.assertEqual(self.client.models.generate_content.call_count, 3)
        self.assertEqual(gemini_client.default_retry_policy(),
                         gemini_client.RetryPolicy(max_attempts=3, base_delay_seconds=1, max_delay_seconds=10))

    def test_parse_json_text_accepts_fences_and_rejects_invalid_json(self) -> None:
        self.assertEqual(gemini_client.parse_json_text('```json\n{"a": 1}\n```'), {"a": 1})
        with self.assertRaisesRegex(ValueError, "invalid JSON"):
            gemini_client.parse_json_text("{not json")
        with self.assertRaisesRegex(ValueError, "empty"):
            gemini_client.parse_json_text("  ")


class GenerateStructuredTests(ClientTestCase):
    def test_uses_sdk_parsed_object_without_streaming(self) -> None:
        self.client.models.generate_content.return_value = fake_response('{"value": 1}', parsed=Answer(value=7))
        parsed, usage = gemini_client.generate_structured("prompt", Answer, model="m")
        self.assertEqual(parsed.value, 7)
        self.assertEqual(usage["prompt_tokens"], 3)

    def test_thinking_budget_and_timeout_are_set_only_when_requested(self) -> None:
        self.client.models.generate_content.return_value = fake_response('{"value": 1}')
        gemini_client.generate_structured("prompt", Answer, model="m", thinking_budget=0, timeout_seconds=15)
        config = self.client.models.generate_content.call_args.kwargs["config"]
        self.assertEqual(config.thinking_config.thinking_budget, 0)
        self.assertEqual(config.http_options.timeout, 15_000)
        gemini_client.generate_structured("prompt", Answer, model="m")
        config = self.client.models.generate_content.call_args.kwargs["config"]
        self.assertIsNone(config.thinking_config)
        self.assertIsNone(config.http_options)

    def test_empty_response_raises(self) -> None:
        self.client.models.generate_content.return_value = fake_response("")
        with self.assertRaisesRegex(ValueError, "empty response"):
            gemini_client.generate_structured("prompt", Answer, model="m")


class StreamingTests(ClientTestCase):
    streaming = True

    def test_structured_output_is_parsed_from_the_joined_chunks(self) -> None:
        self.client.models.generate_content_stream.return_value = stream(
            chunk('{"val'), chunk(None), chunk('ue": 42}', types.FinishReason.STOP, usage_metadata(9)),
        )
        parsed, usage = gemini_client.generate_structured("prompt", Answer, model="m", system_instruction="sys")
        self.assertEqual(parsed, Answer(value=42))
        self.assertEqual(usage["total_tokens"], 9)
        self.assertEqual(self.client.models.generate_content_stream.call_args.kwargs["config"].system_instruction, "sys")
        self.client.models.generate_content.assert_not_called()

    def test_json_mode_uses_the_finish_reason_of_the_last_chunk(self) -> None:
        self.client.models.generate_content_stream.return_value = stream(
            chunk('{"nodes": ['), chunk('"a"', types.FinishReason.MAX_TOKENS, usage_metadata()),
        )
        with self.assertRaisesRegex(ValueError, "truncated"):
            gemini_client.generate_json("prompt", model="m")

    def test_error_in_the_middle_of_the_stream_retries_the_whole_call(self) -> None:
        self.client.models.generate_content_stream.side_effect = [
            stream(chunk('{"value"'), error=httpx.ReadTimeout("stalled")),
            stream(chunk('{"value": 1}', types.FinishReason.STOP, usage_metadata())),
        ]
        with self.assertLogs(gemini_client.logger, "WARNING") as logs:
            parsed, _ = gemini_client.generate_structured("prompt", Answer, model="m")
        self.assertEqual(parsed.value, 1)
        self.assertEqual(self.client.models.generate_content_stream.call_count, 2)
        self.assertIn("after 8 streamed characters", logs.output[0])

    def test_explicit_stream_flag_overrides_the_setting(self) -> None:
        self.client.models.generate_content.return_value = fake_response('{"value": 3}')
        parsed, _ = gemini_client.generate_structured("prompt", Answer, model="m", stream=False)
        self.assertEqual(parsed.value, 3)
        self.client.models.generate_content_stream.assert_not_called()


class RetryTests(ClientTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.policy = gemini_client.RetryPolicy(max_attempts=3, base_delay_seconds=1, max_delay_seconds=10)

    def call(self):
        return gemini_client._call_with_retries("m", "prompt", None, self.policy)

    def test_retries_overload_and_network_errors_then_succeeds(self) -> None:
        self.client.models.generate_content.side_effect = [
            server_error(503), httpx.ConnectError("reset"), fake_response("ok"),
        ]
        self.assertEqual(self.call().text, "ok")
        self.assertEqual(self.sleep.call_count, 2)

    def test_raises_unavailable_error_with_hint_after_the_last_attempt(self) -> None:
        self.client.models.generate_content.side_effect = server_error(503)
        with self.assertRaisesRegex(gemini_client.GeminiUnavailableError,
                                    "unavailable after 3 attempt.*503 high demand.*ARCHGUARD_LLM_MAX_ATTEMPTS") as caught:
            self.call()
        self.assertIsInstance(caught.exception.__cause__, errors.ServerError)
        self.assertEqual(self.client.models.generate_content.call_count, 3)

    def test_does_not_retry_non_transient_errors(self) -> None:
        self.client.models.generate_content.side_effect = server_error(400)
        with self.assertRaises(errors.ClientError):
            self.call()
        self.sleep.assert_not_called()

    def test_waits_at_least_the_server_retry_delay(self) -> None:
        details = [{"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "7s"}]
        self.client.models.generate_content.side_effect = [server_error(429, details), fake_response("ok")]
        self.call()
        self.assertGreaterEqual(self.sleep.call_args.args[0], 7)

    def test_exhausted_daily_quota_fails_at_once(self) -> None:
        details = [
            {"@type": "type.googleapis.com/google.rpc.QuotaFailure",
             "violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]},
            {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "5s"},
        ]
        self.client.models.generate_content.side_effect = server_error(429, details)
        with self.assertRaisesRegex(gemini_client.GeminiUnavailableError, "quota is exhausted.*ARCHGUARD_MODEL"):
            self.call()
        self.assertEqual(self.client.models.generate_content.call_count, 1)
        self.sleep.assert_not_called()

    def test_reset_later_than_the_max_retry_delay_fails_at_once(self) -> None:
        details = [{"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "7854s"}]
        self.client.models.generate_content.side_effect = server_error(429, details)
        with self.assertRaisesRegex(gemini_client.GeminiUnavailableError, "resets in about 131 minute"):
            self.call()
        self.sleep.assert_not_called()

    def test_backoff_doubles_and_is_capped(self) -> None:
        self.assertLessEqual(self.policy.delay(1), 1.2)
        self.assertGreaterEqual(self.policy.delay(3), 3.2)
        self.assertEqual(self.policy.delay(10), 10)
        self.assertEqual(self.policy.delay(1, hint=60), 10)

    def test_rejects_invalid_policies(self) -> None:
        with self.assertRaisesRegex(ValueError, "max_attempts"):
            gemini_client.RetryPolicy(max_attempts=0)
        with self.assertRaisesRegex(ValueError, "delays"):
            gemini_client.RetryPolicy(base_delay_seconds=5, max_delay_seconds=1)


class ClientConfigurationTests(unittest.TestCase):
    def test_client_uses_the_configured_timeout(self) -> None:
        gemini_client.get_client.cache_clear()
        self.addCleanup(gemini_client.get_client.cache_clear)
        with patch.object(gemini_client, "get_llm_settings", return_value=settings(timeout_seconds=45)), \
                patch("google.genai.Client") as client_class:
            gemini_client.get_client()
        self.assertEqual(client_class.call_args.kwargs["http_options"].timeout, 45_000)
        self.assertEqual(client_class.call_args.kwargs["api_key"], "test-key")


if __name__ == "__main__":
    unittest.main()
