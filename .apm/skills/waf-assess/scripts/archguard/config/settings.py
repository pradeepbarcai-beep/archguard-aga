"""Application settings loaded from the environment and the workspace .env file.

Two locations are used:

- ``PACKAGE_DIR`` (the ``archguard`` package) holds the bundled resources:
  scoring profiles and the guardrail policy in ``archguard/config``.
- The workspace (the current working directory, normally the project root of
  the harness that runs the MCP server or skill scripts) holds the ``.env``
  file, the architecture documents, ``data/`` and ``docker-compose.yml``.
  Relative path settings are resolved against it.
"""

import os
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Dict, Optional
from urllib.parse import urlsplit


PACKAGE_DIR = Path(__file__).resolve().parents[1]
_ENV_FILE_VARIABLE = "ARCHGUARD_ENV_FILE"
_NEO4J_VARIABLES = (
    "NEO4J_URI",
    "NEO4J_USERNAME",
    "NEO4J_PASSWORD",
    "NEO4J_DATABASE",
)
_NEO4J_URI_SCHEMES = {"bolt", "bolt+s", "bolt+ssc", "neo4j", "neo4j+s", "neo4j+ssc"}
_TRUE_VALUES = {"1", "true", "yes"}
_ENV_KEY_PATTERN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
# An MCP config reference such as ${NEO4J_PASSWORD} that the harness did not expand.
_UNRESOLVED_REFERENCE = re.compile(r"\$\{(env:)?[A-Za-z_][A-Za-z0-9_]*\}\Z")


@dataclass(frozen=True)
class Settings:
    """Validated connection and storage settings for the knowledge graph."""

    neo4j_uri: str = ""
    neo4j_username: str = ""
    neo4j_password: str = field(default="", repr=False)
    neo4j_database: str = ""
    skip_docker_check: bool = False
    graph_backend: str = "auto"
    kuzu_db_path: Path = field(default_factory=lambda: workspace_dir() / ".archguard" / "kuzu_db")

    @classmethod
    def from_env(cls, env_file: Optional[Path] = None) -> "Settings":
        """Load settings, preferring process environment variables over .env."""
        file_values = _read_env_file(env_file or default_env_file())
        backend = _env_value("ARCHGUARD_GRAPH_BACKEND", file_values, "auto").strip().lower()
        if backend not in ("auto", "neo4j", "kuzu"):
            raise ValueError(
                f"ARCHGUARD_GRAPH_BACKEND must be one of 'auto', 'neo4j', 'kuzu' (got '{backend}')."
            )

        kuzu_db_path_val = _env_value("ARCHGUARD_KUZU_DB_PATH", file_values, ".archguard/kuzu_db")
        kuzu_db_path = workspace_path(kuzu_db_path_val)

        values = {
            name: _process_value(name) or file_values.get(name)
            for name in _NEO4J_VARIABLES
        }

        missing = [
            name for name, value in values.items()
            if value is None or not value.strip()
        ]

        if missing and backend == "neo4j":
            raise ValueError(
                "Missing required Neo4j environment variables: "
                + ", ".join(missing)
            )

        normalized = {name: (value or "").strip() for name, value in values.items()}
        if normalized["NEO4J_URI"]:
            _validate_neo4j_uri(normalized["NEO4J_URI"])
        skip_docker_check = _env_value("ARCHGUARD_SKIP_DOCKER_CHECK", file_values)

        return cls(
            neo4j_uri=normalized["NEO4J_URI"],
            neo4j_username=normalized["NEO4J_USERNAME"],
            neo4j_password=normalized["NEO4J_PASSWORD"],
            neo4j_database=normalized["NEO4J_DATABASE"],
            skip_docker_check=skip_docker_check.strip().lower() in _TRUE_VALUES,
            graph_backend=backend,
            kuzu_db_path=kuzu_db_path,
        )


def workspace_dir() -> Path:
    """The workspace: relative paths and the default .env file are resolved here."""
    return Path.cwd().resolve()


def default_env_file() -> Path:
    """``ARCHGUARD_ENV_FILE`` if set, otherwise ``.env`` in the workspace."""
    configured = _process_value(_ENV_FILE_VARIABLE) or ""
    return workspace_path(configured) if configured else workspace_dir() / ".env"


def workspace_path(value: str) -> Path:
    """Resolve a path setting; relative paths are anchored at the workspace."""
    path = Path(value).expanduser()
    return (path if path.is_absolute() else workspace_dir() / path).resolve()


def _read_env_file(path: Path) -> Dict[str, str]:
    """Read simple KEY=VALUE entries without adding a dotenv dependency."""
    if not path.is_file():
        return {}

    values: Dict[str, str] = {}
    with path.open(encoding="utf-8") as env_file:
        for line_number, line in enumerate(env_file, start=1):
            entry = line.strip()
            if not entry or entry.startswith("#"):
                continue
            if entry.startswith("export "):
                entry = entry[len("export "):].lstrip()

            key, separator, raw_value = entry.partition("=")
            key = key.strip()
            if not separator or not _ENV_KEY_PATTERN.fullmatch(key):
                raise ValueError(
                    "Invalid environment entry at "
                    f"{path}:{line_number}; expected KEY=VALUE."
                )

            raw_value = raw_value.strip()
            if raw_value.startswith(("'", '"')):
                quote = raw_value[0]
                closing_quote = raw_value.find(quote, 1)
                if closing_quote < 0:
                    raise ValueError(
                        f"Unterminated quoted value at {path}:{line_number}."
                    )
                trailing = raw_value[closing_quote + 1:].strip()
                if trailing and not trailing.startswith("#"):
                    raise ValueError(
                        f"Unexpected text after quoted value at {path}:{line_number}."
                    )
                value = raw_value[1:closing_quote]
            else:
                value = re.split(r"\s+#", raw_value, maxsplit=1)[0].rstrip()

            values[key] = value

    return values


def _validate_neo4j_uri(uri: str) -> None:
    try:
        parsed_uri = urlsplit(uri)
        hostname = parsed_uri.hostname
        parsed_uri.port
    except ValueError as error:
        raise ValueError("NEO4J_URI must be a valid Neo4j connection URI.") from error

    if parsed_uri.scheme not in _NEO4J_URI_SCHEMES or not hostname:
        schemes = ", ".join(sorted(_NEO4J_URI_SCHEMES))
        raise ValueError(
            f"NEO4J_URI must include a host and use one of these schemes: {schemes}."
        )


def _process_value(name: str) -> Optional[str]:
    """A process environment value, or None when it is unset, empty or an unexpanded ``${VAR}`` reference.

    MCP configurations pass settings as ``${VAR}`` references; when the variable
    is not set, some harnesses pass an empty or unexpanded value, which must not
    hide the value in the .env file.
    """
    value = os.environ.get(name, "").strip()
    return value if value and not _UNRESOLVED_REFERENCE.match(value) else None


def _env_value(name: str, file_values: Dict[str, str], default: str = "") -> str:
    """Return a stripped value, preferring the process environment over .env."""
    return (_process_value(name) or file_values.get(name, default)).strip()


def _resource_path(value: str, default: Path) -> Path:
    """Resolve a bundled resource setting (scoring profile, guardrails).

    Without a value the bundled default is used. A relative value is looked up
    in the workspace first and then in the package, so both
    ``my-profiles/x.json`` and ``config/scoring/waf_checklist_v1.json`` work.
    """
    if not value:
        return default
    path = workspace_path(value)
    if path.exists() or Path(value).is_absolute():
        return path
    packaged = (PACKAGE_DIR / value).resolve()
    return packaged if packaged.exists() else path


def _positive_int(name: str, value: str) -> int:
    try:
        number = int(value)
    except ValueError as error:
        raise ValueError(f"{name} must be a positive integer.") from error
    if number < 1:
        raise ValueError(f"{name} must be a positive integer.")
    return number


def _positive_float(name: str, value: str) -> float:
    try:
        number = float(value)
    except ValueError as error:
        raise ValueError(f"{name} must be a positive number.") from error
    if not number > 0 or number == float("inf"):
        raise ValueError(f"{name} must be a positive number.")
    return number


@dataclass(frozen=True)
class LLMSettings:
    """Gemini access settings for the scoring engine and the KG extraction.

    Supports both the Gemini Developer API (AI Studio API key) and Vertex AI,
    selected with GOOGLE_GENAI_USE_VERTEXAI, the same switch the google-genai
    SDK uses.
    """

    use_vertexai: bool
    api_key: Optional[str] = field(default=None, repr=False)
    project: Optional[str] = None
    location: Optional[str] = None
    model: str = "gemini-2.5-flash"
    synthesis_model: Optional[str] = None
    # Retries for transient failures (overload, rate limits, network errors).
    max_attempts: int = 6
    retry_delay_seconds: float = 5.0
    max_retry_delay_seconds: float = 120.0
    # Per-request timeout; google-genai also sends it as the server deadline.
    timeout_seconds: float = 600.0
    streaming: bool = True

    @classmethod
    def from_env(cls, env_file: Optional[Path] = None) -> "LLMSettings":
        file_values = _read_env_file(env_file or default_env_file())
        use_vertexai = (
            _env_value("GOOGLE_GENAI_USE_VERTEXAI", file_values).lower()
            in _TRUE_VALUES
        )
        api_key = _env_value("GOOGLE_API_KEY", file_values) or None
        project = _env_value("GOOGLE_CLOUD_PROJECT", file_values) or None
        location = _env_value("GOOGLE_CLOUD_LOCATION", file_values) or None

        # Each backend needs a different set of credentials.
        if use_vertexai and (not project or not location):
            raise ValueError(
                "GOOGLE_CLOUD_PROJECT and GOOGLE_CLOUD_LOCATION are required "
                "when GOOGLE_GENAI_USE_VERTEXAI is enabled."
            )
        if not use_vertexai and not api_key:
            raise ValueError(
                "GOOGLE_API_KEY is required unless GOOGLE_GENAI_USE_VERTEXAI "
                "is enabled."
            )

        retry_delay = _positive_float(
            "ARCHGUARD_LLM_RETRY_DELAY", _env_value("ARCHGUARD_LLM_RETRY_DELAY", file_values, "5")
        )
        max_retry_delay = _positive_float(
            "ARCHGUARD_LLM_MAX_RETRY_DELAY", _env_value("ARCHGUARD_LLM_MAX_RETRY_DELAY", file_values, "120")
        )
        if max_retry_delay < retry_delay:
            raise ValueError("ARCHGUARD_LLM_MAX_RETRY_DELAY must be at least ARCHGUARD_LLM_RETRY_DELAY.")

        return cls(
            use_vertexai=use_vertexai,
            api_key=api_key,
            project=project,
            location=location,
            model=_env_value("ARCHGUARD_MODEL", file_values, "gemini-2.5-flash"),
            synthesis_model=_env_value("ARCHGUARD_SYNTHESIS_MODEL", file_values) or None,
            max_attempts=_positive_int(
                "ARCHGUARD_LLM_MAX_ATTEMPTS", _env_value("ARCHGUARD_LLM_MAX_ATTEMPTS", file_values, "6")
            ),
            retry_delay_seconds=retry_delay,
            max_retry_delay_seconds=max_retry_delay,
            timeout_seconds=_positive_float(
                "ARCHGUARD_LLM_TIMEOUT", _env_value("ARCHGUARD_LLM_TIMEOUT", file_values, "600")
            ),
            streaming=_env_value("ARCHGUARD_LLM_STREAMING", file_values, "true").lower() in _TRUE_VALUES,
        )


@dataclass(frozen=True)
class AssessmentSettings:
    """Settings for architecture document assessment (no credentials needed)."""

    scoring_profile: Path
    document_root: Path
    max_document_chars: int = 200_000
    llm_concurrency: int = 4
    guardrails: Path = PACKAGE_DIR / "config" / "guardrails.json"

    @classmethod
    def from_env(cls, env_file: Optional[Path] = None) -> "AssessmentSettings":
        file_values = _read_env_file(env_file or default_env_file())
        return cls(
            scoring_profile=_resource_path(
                _env_value("ARCHGUARD_SCORING_PROFILE", file_values),
                PACKAGE_DIR / "config" / "scoring" / "waf_pillar_v1.json",
            ),
            document_root=workspace_path(
                _env_value("ARCHGUARD_DOCUMENT_ROOT", file_values, ".")
            ),
            max_document_chars=_positive_int(
                "ARCHGUARD_MAX_DOC_CHARS",
                _env_value("ARCHGUARD_MAX_DOC_CHARS", file_values, "200000"),
            ),
            llm_concurrency=_positive_int(
                "ARCHGUARD_LLM_CONCURRENCY",
                _env_value("ARCHGUARD_LLM_CONCURRENCY", file_values, "4"),
            ),
            guardrails=_resource_path(
                _env_value("ARCHGUARD_GUARDRAILS", file_values),
                PACKAGE_DIR / "config" / "guardrails.json",
            ),
        )


# The assessment and LLM settings are loaded lazily so that Neo4j-only
# commands (such as the graph loader) never require Gemini credentials.
@lru_cache(maxsize=1)
def get_llm_settings() -> LLMSettings:
    """Return the validated Gemini settings, loading them on first use."""
    return LLMSettings.from_env()


@lru_cache(maxsize=1)
def get_assessment_settings() -> AssessmentSettings:
    """Return the validated assessment settings, loading them on first use."""
    return AssessmentSettings.from_env()


settings = Settings.from_env()

__all__ = [
    "AssessmentSettings",
    "LLMSettings",
    "PACKAGE_DIR",
    "Settings",
    "default_env_file",
    "get_assessment_settings",
    "get_llm_settings",
    "settings",
    "workspace_dir",
    "workspace_path",
]
