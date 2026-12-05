"""Tests for the Gemini and assessment settings."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from archguard.config import settings as settings_module
from archguard.config.settings import PACKAGE_DIR, AssessmentSettings, LLMSettings, Settings


class SettingsTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.env_file = Path(directory.name) / ".env"
        self.env_file.write_text("", encoding="utf-8")
        # Ignore any real Gemini variables from the developer's shell.
        names = [name for name in os.environ if name.startswith(("GOOGLE_", "ARCHGUARD_"))]
        patcher = patch.dict(os.environ, {}, clear=False)
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in names:
            os.environ.pop(name, None)

    def test_ai_studio_requires_api_key(self) -> None:
        with self.assertRaisesRegex(ValueError, "GOOGLE_API_KEY"):
            LLMSettings.from_env(self.env_file)
        self.env_file.write_text("GOOGLE_API_KEY=abc\nARCHGUARD_MODEL=my-model\n", encoding="utf-8")
        llm = LLMSettings.from_env(self.env_file)
        self.assertFalse(llm.use_vertexai)
        self.assertEqual(llm.model, "my-model")
        self.assertNotIn("abc", repr(llm))

    def test_vertex_requires_project_and_location(self) -> None:
        self.env_file.write_text("GOOGLE_GENAI_USE_VERTEXAI=true\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "GOOGLE_CLOUD_PROJECT"):
            LLMSettings.from_env(self.env_file)
        self.env_file.write_text(
            "GOOGLE_GENAI_USE_VERTEXAI=true\nGOOGLE_CLOUD_PROJECT=p\nGOOGLE_CLOUD_LOCATION=us-central1\n",
            encoding="utf-8",
        )
        self.assertTrue(LLMSettings.from_env(self.env_file).use_vertexai)

    def test_retry_timeout_and_streaming_defaults_and_validation(self) -> None:
        self.env_file.write_text("GOOGLE_API_KEY=abc\n", encoding="utf-8")
        llm = LLMSettings.from_env(self.env_file)
        self.assertEqual(llm.model, "gemini-2.5-flash")
        self.assertEqual((llm.max_attempts, llm.retry_delay_seconds, llm.max_retry_delay_seconds), (6, 5.0, 120.0))
        self.assertEqual(llm.timeout_seconds, 600.0)
        self.assertTrue(llm.streaming)

        self.env_file.write_text(
            "GOOGLE_API_KEY=abc\nARCHGUARD_LLM_MAX_ATTEMPTS=3\nARCHGUARD_LLM_RETRY_DELAY=0.5\n"
            "ARCHGUARD_LLM_MAX_RETRY_DELAY=30\nARCHGUARD_LLM_TIMEOUT=90\nARCHGUARD_LLM_STREAMING=false\n",
            encoding="utf-8",
        )
        llm = LLMSettings.from_env(self.env_file)
        self.assertEqual((llm.max_attempts, llm.retry_delay_seconds, llm.max_retry_delay_seconds), (3, 0.5, 30.0))
        self.assertEqual(llm.timeout_seconds, 90.0)
        self.assertFalse(llm.streaming)

        for entry, message in (
            ("ARCHGUARD_LLM_MAX_ATTEMPTS=0", "positive integer"),
            ("ARCHGUARD_LLM_TIMEOUT=-1", "positive number"),
            ("ARCHGUARD_LLM_RETRY_DELAY=abc", "positive number"),
            ("ARCHGUARD_LLM_RETRY_DELAY=10\nARCHGUARD_LLM_MAX_RETRY_DELAY=5", "at least"),
        ):
            with self.subTest(entry=entry):
                self.env_file.write_text(f"GOOGLE_API_KEY=abc\n{entry}\n", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, message):
                    LLMSettings.from_env(self.env_file)

    def test_assessment_defaults_and_validation(self) -> None:
        assessment = AssessmentSettings.from_env(self.env_file)
        self.assertEqual(assessment.document_root, Path.cwd().resolve())
        self.assertEqual(assessment.scoring_profile, PACKAGE_DIR / "config" / "scoring" / "waf_pillar_v1.json")
        self.assertEqual(assessment.guardrails, PACKAGE_DIR / "config" / "guardrails.json")
        self.env_file.write_text("ARCHGUARD_LLM_CONCURRENCY=0\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "positive integer"):
            AssessmentSettings.from_env(self.env_file)

    def test_relative_paths_use_the_workspace_and_fall_back_to_the_package(self) -> None:
        workspace = Path(self.env_file).parent
        (workspace / "profiles").mkdir()
        (workspace / "profiles" / "mine.json").write_text("{}", encoding="utf-8")
        self.env_file.write_text(
            "ARCHGUARD_DOCUMENT_ROOT=docs\n"
            "ARCHGUARD_SCORING_PROFILE=profiles/mine.json\n"
            "ARCHGUARD_GUARDRAILS=config/guardrails.json\n",
            encoding="utf-8",
        )
        with patch.object(settings_module, "workspace_dir", return_value=workspace.resolve()):
            assessment = AssessmentSettings.from_env(self.env_file)
        self.assertEqual(assessment.document_root, workspace.resolve() / "docs")
        self.assertEqual(assessment.scoring_profile, workspace.resolve() / "profiles" / "mine.json")
        # Not in the workspace, so the bundled file is used.
        self.assertEqual(assessment.guardrails, PACKAGE_DIR / "config" / "guardrails.json")

    def test_empty_or_unexpanded_process_values_fall_back_to_the_env_file(self) -> None:
        self.env_file.write_text("GOOGLE_API_KEY=from-file\nARCHGUARD_MODEL=file-model\n", encoding="utf-8")
        os.environ["GOOGLE_API_KEY"] = "${GOOGLE_API_KEY}"
        os.environ["ARCHGUARD_MODEL"] = ""
        llm = LLMSettings.from_env(self.env_file)
        self.assertEqual((llm.api_key, llm.model), ("from-file", "file-model"))
        os.environ["GOOGLE_API_KEY"] = "from-shell"
        self.assertEqual(LLMSettings.from_env(self.env_file).api_key, "from-shell")

    def test_neo4j_settings_ignore_unexpanded_mcp_references(self) -> None:
        self.env_file.write_text(
            "NEO4J_URI=bolt://localhost:7687\nNEO4J_USERNAME=neo4j\nNEO4J_PASSWORD=secret123\nNEO4J_DATABASE=neo4j\n",
            encoding="utf-8",
        )
        os.environ["NEO4J_PASSWORD"] = "${NEO4J_PASSWORD}"
        os.environ["NEO4J_URI"] = ""
        settings = Settings.from_env(self.env_file)
        self.assertEqual((settings.neo4j_uri, settings.neo4j_password), ("bolt://localhost:7687", "secret123"))

    def test_env_file_defaults_to_the_workspace_and_can_be_overridden(self) -> None:
        workspace = Path(self.env_file).parent.resolve()
        with patch.object(settings_module, "workspace_dir", return_value=workspace):
            self.assertEqual(settings_module.default_env_file(), workspace / ".env")
            os.environ["ARCHGUARD_ENV_FILE"] = "config/archguard.env"
            self.assertEqual(settings_module.default_env_file(), workspace / "config" / "archguard.env")


if __name__ == "__main__":
    unittest.main()
