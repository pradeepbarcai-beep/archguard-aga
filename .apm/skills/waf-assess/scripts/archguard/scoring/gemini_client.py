"""The only module that calls the Gemini API (google-genai SDK).

Keeping every model call here means:
- tests mock one place (``generate_structured`` / ``cache_document``);
- AI Studio vs Vertex AI selection, timeouts, retries, streaming, and token
  accounting are handled once;
- efficiency features (structured output, context caching) are applied
  consistently.

Generation calls stream by default (``ARCHGUARD_LLM_STREAMING``): the text is
collected chunk by chunk and parsed once complete. An error while opening or
reading the stream retries the whole call with the same retry policy.
"""

import json
import logging
import random
import re
import time
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple, Type, TypeVar, Union

from pydantic import BaseModel

from archguard.config.settings import get_llm_settings


logger = logging.getLogger(__name__)

SchemaT = TypeVar("SchemaT", bound=BaseModel)
Contents = Union[str, List[Any]]

# Transient HTTP status codes worth retrying (timeouts, rate limits and server errors).
_RETRYABLE_CODES = {408, 429, 500, 502, 503, 504}
_RETRY_DELAY = re.compile(r"(\d+(?:\.\d+)?)s\Z")
# Explicit caches need a minimum prompt size; below roughly this many
# characters we skip explicit caching and rely on implicit prefix caching.
MIN_CACHE_CHARS = 8_000
_JSON_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)
_UNAVAILABLE_HINT = (
    "The model is overloaded or unreachable; try again later, or raise "
    "ARCHGUARD_LLM_MAX_ATTEMPTS or change ARCHGUARD_MODEL."
)


class GeminiUnavailableError(RuntimeError):
    """Gemini kept failing with a transient error (overload, rate limit, network) after all retries."""


@dataclass(frozen=True)
class RetryPolicy:
    """Exponential backoff with jitter for transient Gemini failures."""

    max_attempts: int = 4
    base_delay_seconds: float = 2.0
    max_delay_seconds: float = 60.0

    def __post_init__(self) -> None:
        if isinstance(self.max_attempts, bool) or not isinstance(self.max_attempts, int) or self.max_attempts < 1:
            raise ValueError("RetryPolicy.max_attempts must be a positive integer.")
        if self.base_delay_seconds < 0 or self.max_delay_seconds < self.base_delay_seconds:
            raise ValueError("RetryPolicy delays must satisfy 0 <= base_delay_seconds <= max_delay_seconds.")

    def delay(self, attempt: int, hint: Optional[float] = None) -> float:
        """Seconds to wait after failed ``attempt``; a server-provided retry delay is a lower bound."""
        backoff = self.base_delay_seconds * 2 ** (attempt - 1) * random.uniform(0.8, 1.2)
        return min(self.max_delay_seconds, max(backoff, hint or 0.0))


DEFAULT_RETRY_POLICY = RetryPolicy()


def default_retry_policy() -> RetryPolicy:
    """The retry policy configured with the ARCHGUARD_LLM_* settings."""
    llm = get_llm_settings()
    return RetryPolicy(
        max_attempts=llm.max_attempts,
        base_delay_seconds=llm.retry_delay_seconds,
        max_delay_seconds=llm.max_retry_delay_seconds,
    )


@dataclass(frozen=True)
class _Result:
    """The parts of a (streamed or single) Gemini response that callers use."""

    text: str
    usage_metadata: Any
    finish_reason: Optional[str]
    parsed: Any = None


@lru_cache(maxsize=1)
def get_client() -> Any:
    """Create the google-genai client for AI Studio or Vertex AI, once."""
    from google import genai  # Imported lazily so offline code paths never need it.
    from google.genai import types

    llm = get_llm_settings()
    http_options = types.HttpOptions(timeout=int(llm.timeout_seconds * 1000))
    if llm.use_vertexai:
        return genai.Client(
            vertexai=True, project=llm.project, location=llm.location, http_options=http_options
        )
    return genai.Client(api_key=llm.api_key, http_options=http_options)


def generate_structured(
    contents: Contents,
    schema: Type[SchemaT],
    *,
    model: str,
    temperature: float = 0.0,
    system_instruction: Optional[str] = None,
    cached_content: Optional[str] = None,
    retry_policy: Optional[RetryPolicy] = None,
    stream: Optional[bool] = None,
    thinking_budget: Optional[int] = None,
    timeout_seconds: Optional[float] = None,
) -> Tuple[SchemaT, Dict[str, int]]:
    """Call Gemini with a JSON response schema and return the parsed model and token usage.

    ``retry_policy`` defaults to the configured policy and ``stream`` to
    ``ARCHGUARD_LLM_STREAMING``. ``thinking_budget`` (0 disables thinking on
    Flash models) and ``timeout_seconds`` (instead of ``ARCHGUARD_LLM_TIMEOUT``)
    are for small, latency-sensitive calls such as the topic guard.
    """

    from google.genai import types

    config = types.GenerateContentConfig(
        temperature=temperature,
        response_mime_type="application/json",
        response_schema=schema,
        # With a cache, the system instruction lives inside the cache.
        system_instruction=None if cached_content else system_instruction,
        cached_content=cached_content,
        thinking_config=None if thinking_budget is None else types.ThinkingConfig(thinking_budget=thinking_budget),
        http_options=None if timeout_seconds is None else types.HttpOptions(timeout=int(timeout_seconds * 1000)),
    )
    result = _call_with_retries(model, contents, config, retry_policy or default_retry_policy(), _streaming(stream))

    parsed = result.parsed
    if not isinstance(parsed, schema):
        # Streamed responses (and unparsed single responses) are validated from the text.
        if not result.text.strip():
            raise ValueError("Gemini returned an empty response.")
        parsed = schema.model_validate_json(result.text)
    return parsed, _usage(result)


def generate_json(
    contents: Contents,
    *,
    model: str,
    temperature: float = 0.0,
    system_instruction: Optional[str] = None,
    max_output_tokens: Optional[int] = None,
    retry_policy: Optional[RetryPolicy] = None,
    stream: Optional[bool] = None,
) -> Tuple[Any, Dict[str, int]]:
    """Call Gemini in JSON mode without a response schema and return the decoded JSON.

    Used when the expected JSON has free-form objects (such as graph node
    ``properties``) that a response schema cannot describe. A truncated
    response raises ``ValueError`` instead of returning partial JSON, and
    exhausted retries raise ``GeminiUnavailableError``.
    """
    from google.genai import types

    config = types.GenerateContentConfig(
        temperature=temperature,
        response_mime_type="application/json",
        system_instruction=system_instruction,
        max_output_tokens=max_output_tokens,
    )
    result = _call_with_retries(model, contents, config, retry_policy or default_retry_policy(), _streaming(stream))
    usage = _usage(result)

    if result.finish_reason == "MAX_TOKENS":
        raise ValueError(
            f"Gemini response was truncated at the output token limit "
            f"({usage.get('output_tokens', 0)} output tokens); send a smaller input."
        )
    return parse_json_text(result.text), usage


def parse_json_text(text: str) -> Any:
    """Decode model JSON output, tolerating a surrounding markdown code fence."""
    cleaned = _JSON_FENCE.sub("", text.strip()).strip()
    if not cleaned:
        raise ValueError("Gemini returned an empty response.")
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as error:
        raise ValueError(
            f"Gemini returned invalid JSON at line {error.lineno}, column {error.colno}: {error.msg}"
        ) from error


def _streaming(stream: Optional[bool]) -> bool:
    return get_llm_settings().streaming if stream is None else stream


def _call_with_retries(
    model: str,
    contents: Contents,
    config: Any,
    policy: RetryPolicy = DEFAULT_RETRY_POLICY,
    stream: bool = False,
) -> _Result:
    """Retry transient API and network errors; other API errors are raised unchanged.

    With ``stream``, errors raised while reading the stream are retried too;
    the partial output is discarded and the whole call is repeated.
    """
    import httpx
    from google.genai import errors

    for attempt in range(1, policy.max_attempts + 1):
        progress = {"chars": 0}
        try:
            if stream:
                return _consume_stream(model, contents, config, progress)
            return _from_response(
                get_client().models.generate_content(model=model, contents=contents, config=config)
            )
        except errors.APIError as error:
            if error.code not in _RETRYABLE_CODES:
                raise
            failure, reason, hint = error, f"HTTP {error.code} {error.message or error.status or ''}", _retry_hint(error)
            if _quota_exhausted(error, hint, policy):
                wait = f" It resets in about {hint / 60:.0f} minute(s)." if hint else ""
                raise GeminiUnavailableError(
                    f"Gemini model {model} quota is exhausted: {reason.strip()}.{wait} Retrying would not help; "
                    "change ARCHGUARD_MODEL, or use a paid tier or Vertex AI."
                ) from error
        except httpx.TransportError as error:
            failure, reason, hint = error, f"{type(error).__name__}: {error}", None

        reason = reason.strip()
        if progress["chars"]:
            reason += f" (after {progress['chars']} streamed characters)"
        if attempt == policy.max_attempts:
            raise GeminiUnavailableError(
                f"Gemini model {model} is unavailable after {attempt} attempt(s): {reason}. {_UNAVAILABLE_HINT}"
            ) from failure
        delay = policy.delay(attempt, hint)
        logger.warning("Gemini call failed (attempt %d/%d): %s. Retrying in %.0fs.",
                       attempt, policy.max_attempts, reason, delay)
        time.sleep(delay)
    raise RuntimeError("Gemini retry loop exited without a response.")


def _consume_stream(model: str, contents: Contents, config: Any, progress: Dict[str, int]) -> _Result:
    """Read a streamed response; usage and finish reason come from the last chunk that has them."""
    started = time.monotonic()
    parts: List[str] = []
    usage_metadata = finish_reason = None
    for chunk in get_client().models.generate_content_stream(model=model, contents=contents, config=config):
        text = getattr(chunk, "text", None)
        if text:
            parts.append(text)
            progress["chars"] += len(text)
        usage_metadata = getattr(chunk, "usage_metadata", None) or usage_metadata
        finish_reason = _finish_reason(chunk) or finish_reason
    logger.debug("Streamed %d characters from %s in %.1fs.", progress["chars"], model, time.monotonic() - started)
    return _Result(text="".join(parts), usage_metadata=usage_metadata, finish_reason=finish_reason)


def _from_response(response: Any) -> _Result:
    return _Result(
        text=getattr(response, "text", None) or "",
        usage_metadata=getattr(response, "usage_metadata", None),
        finish_reason=_finish_reason(response),
        parsed=getattr(response, "parsed", None),
    )


def _finish_reason(response: Any) -> Optional[str]:
    candidates = getattr(response, "candidates", None) or []
    reason = getattr(candidates[0], "finish_reason", None) if candidates else None
    return None if reason is None else str(getattr(reason, "name", reason))


def _error_details(error: Any) -> List[Dict[str, Any]]:
    details = getattr(error, "details", None)
    items = details.get("error", {}).get("details", []) if isinstance(details, dict) else []
    return [item for item in items if isinstance(item, dict)] if isinstance(items, list) else []


def _retry_hint(error: Any) -> Optional[float]:
    """Return the server's RetryInfo delay in seconds (sent with 429 responses), if any."""
    for item in _error_details(error):
        match = _RETRY_DELAY.fullmatch(str(item.get("retryDelay", "")))
        if match:
            return float(match.group(1))
    return None


def _quota_exhausted(error: Any, hint: Optional[float], policy: RetryPolicy) -> bool:
    """True for a 429 that retries cannot fix: a daily quota, or a reset later than the longest retry delay."""
    if error.code != 429:
        return False
    if hint is not None and hint > policy.max_delay_seconds:
        return True
    return any(
        "PerDay" in str(violation.get("quotaId", ""))
        for item in _error_details(error)
        for violation in item.get("violations", []) or []
        if isinstance(violation, dict)
    )


def cache_document(
    text: str,
    *,
    model: str,
    system_instruction: Optional[str] = None,
    ttl_seconds: int = 600,
) -> Optional[str]:
    """Create an explicit context cache for a large document; return its name or None.

    The document is the large, repeated part of every pillar prompt, so
    caching it once saves input tokens across all pillar calls. Failures are
    not fatal: callers fall back to sending the document inline.
    """
    if len(text) < MIN_CACHE_CHARS:
        return None
    from google.genai import errors, types

    try:
        cache = get_client().caches.create(
            model=model,
            config=types.CreateCachedContentConfig(
                contents=[types.Content(role="user", parts=[types.Part(text=text)])],
                system_instruction=system_instruction,
                ttl=f"{ttl_seconds}s",
            ),
        )
    except errors.APIError as error:
        logger.info("Context caching unavailable (%s); sending the document inline.", error)
        return None
    return cache.name


def delete_cache(name: Optional[str]) -> None:
    """Delete a context cache early (best effort; caches also expire by TTL)."""
    if not name:
        return
    from google.genai import errors

    try:
        get_client().caches.delete(name=name)
    except errors.APIError as error:
        logger.info("Could not delete context cache %s: %s", name, error)


def _usage(response: Any) -> Dict[str, int]:
    metadata = getattr(response, "usage_metadata", None)
    if metadata is None:
        return {}
    fields = {
        "prompt_tokens": "prompt_token_count",
        "output_tokens": "candidates_token_count",
        "cached_tokens": "cached_content_token_count",
        "total_tokens": "total_token_count",
    }
    return {key: int(getattr(metadata, attr, 0) or 0) for key, attr in fields.items()}


def merge_usage(*usages: Dict[str, int]) -> Dict[str, int]:
    """Sum token usage dictionaries."""
    total: Dict[str, int] = {}
    for usage in usages:
        for key, value in usage.items():
            total[key] = total.get(key, 0) + value
    return total


__all__ = [
    "DEFAULT_RETRY_POLICY",
    "GeminiUnavailableError",
    "MIN_CACHE_CHARS",
    "RetryPolicy",
    "cache_document",
    "default_retry_policy",
    "delete_cache",
    "generate_json",
    "generate_structured",
    "get_client",
    "merge_usage",
    "parse_json_text",
]
