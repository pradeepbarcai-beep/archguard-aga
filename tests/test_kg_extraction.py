"""Tests for knowledge graph extraction planning, merging and the CLI (Gemini is mocked)."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from archguard.ingestion import kg_extraction
from archguard.ingestion.kg_extraction import (
    TocEntry,
    extract_section,
    load_prompt_template,
    output_filename,
    parse_toc,
    plan_extraction,
)
from archguard.scoring import gemini_client
from tests.helpers import KG_REFERENCES


TOC_TEXT = """0. Test Framework
1. Overview
2. Framework: Big pillar
  2.1 First principle
    2.1.1 Principle overview
  2.2 Second principle
"""

FILLER = "word " * 40

HTML = f"""<html><body><nav id="toc"><a href="#x">ToC</a></nav>
<section id="framework" data-node-type="Framework">
<h1>Test Framework <span class="badge">Framework</span></h1>
<div class="content"><p>Root intro.</p><script>var x = 1;</script></div>
<section id="overview" data-number="1" data-node-type="Section">
<h2><span class="secnum">1</span> Overview <a class="toc-back" href="#toc">TOC</a></h2>
<p data-ext="e1">Overview text.</p>
</section>
<section id="big" data-number="2" data-node-type="Pillar">
<h2>2 Big pillar</h2><p>Pillar intro.</p>
<section id="first" data-number="2.1" data-node-type="Principle">
<h3>2.1 First principle</h3><p>{FILLER}</p>
<section id="first-overview" data-number="2.1.1" data-node-type="Section">
<h4>2.1.1 Principle overview</h4><p>Overview of the first principle.</p>
</section>
</section>
<section id="second" data-number="2.2" data-node-type="Principle">
<h3>2.2 Second principle</h3><p>{FILLER}</p>
<table><tr><th>Product</th></tr><tr><td>BigQuery</td></tr></table>
<img alt="Diagram" src="images/d.svg">
</section>
</section>
<section id="footnotes" data-number="3"><h2>3 Footnotes</h2></section>
</section></body></html>"""


def plan(sections=None, max_chunk_chars=kg_extraction.DEFAULT_MAX_CHUNK_CHARS):
    return plan_extraction(
        HTML,
        parse_toc(TOC_TEXT),
        html_name="test_doc.html",
        output_dir=Path("out"),
        sections=sections,
        max_chunk_chars=max_chunk_chars,
    )


class TocAndPromptTests(unittest.TestCase):
    def test_parses_numbers_titles_and_levels(self) -> None:
        toc = parse_toc(TOC_TEXT)
        self.assertEqual(toc[0], TocEntry("0", "Test Framework"))
        self.assertEqual(toc[4].number, "2.1.1")
        self.assertEqual(toc[4].level, 3)
        self.assertEqual(toc[4].node_id, "sec-2.1.1")

    def test_rejects_unnumbered_and_duplicate_entries(self) -> None:
        with self.assertRaisesRegex(ValueError, "not a numbered entry"):
            parse_toc("1. A\nB\n")
        with self.assertRaisesRegex(ValueError, "duplicates"):
            parse_toc("1. A\n1. B\n")

    def test_real_toc_has_twelve_top_level_sections(self) -> None:
        toc = parse_toc((KG_REFERENCES / "gcp_waf_toc.txt").read_text(encoding="utf-8"))
        self.assertEqual([entry.number for entry in toc if entry.level == 1],
                         [str(number) for number in range(12)])

    def test_prompt_template_drops_execution_input(self) -> None:
        template = load_prompt_template(
            (KG_REFERENCES / "kg-extraction-prompt.md").read_text(encoding="utf-8")
        )
        self.assertIn("{{TARGET_SCOPE}}", template)
        self.assertNotIn("# Execution Input", template)
        with self.assertRaisesRegex(ValueError, "Execution Input"):
            load_prompt_template("# Role\nNo input section.")

    def test_output_filename_uses_number_and_title_slug(self) -> None:
        self.assertEqual(
            output_filename("gcp_waf.html", TocEntry("4", "Well-Architected Framework: Operational excellence pillar")),
            "gcp_waf_04_operational_excellence_pillar.json",
        )
        self.assertEqual(output_filename("gcp_waf.html", TocEntry("10", "AI and ML perspective")),
                         "gcp_waf_10_ai_and_ml_perspective.json")


class PlanExtractionTests(unittest.TestCase):
    def test_small_sections_are_one_call_and_html_is_cleaned(self) -> None:
        plans = plan()
        self.assertEqual([item.entry.number for item in plans], ["0", "1", "2"])
        self.assertEqual(plans[1].output_path, Path("out/test_doc_01_overview.json"))
        self.assertTrue(all(len(item.chunks) == 1 for item in plans))

        overview = plans[1].chunks[0].html
        self.assertIn("Overview text.", overview)
        self.assertNotIn("toc-back", overview)
        self.assertNotIn("data-ext", overview)
        self.assertIn('data-number="1"', overview)

    def test_root_section_excludes_other_top_level_sections(self) -> None:
        root = plan(sections=["0"])[0].chunks[0]
        self.assertIn("Root intro.", root.html)
        self.assertNotIn("Overview text.", root.html)
        self.assertNotIn("var x", root.html)
        self.assertIn("own content only", root.scope)

    def test_large_sections_split_on_subsections(self) -> None:
        chunks = plan(sections=["2"], max_chunk_chars=320)[0].chunks
        self.assertEqual(len(chunks), 2)
        self.assertIn("2 Framework: Big pillar (own content only", chunks[0].scope)
        self.assertIn("2.1 First principle", chunks[0].scope)
        self.assertIn("Pillar intro.", chunks[0].html)
        self.assertNotIn("Second principle", chunks[0].html)
        self.assertEqual(chunks[1].scope, "2.2 Second principle")
        self.assertIn("<table>", chunks[1].html)
        self.assertIn('alt="Diagram"', chunks[1].html)

    def test_rejects_unknown_sections_and_bad_limits(self) -> None:
        with self.assertRaisesRegex(ValueError, "Unknown top-level"):
            plan(sections=["7"])
        with self.assertRaisesRegex(ValueError, "top-level ToC number"):
            plan(sections=["2.1"])
        with self.assertRaisesRegex(ValueError, "positive"):
            plan(max_chunk_chars=0)


class ExtractSectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.toc = parse_toc(TOC_TEXT)
        self.section_plan = plan(sections=["2"], max_chunk_chars=320)[0]
        self.responses = [
            {
                "metadata": {"source_document": "ignored"},
                "nodes": [
                    {"id": "sec-2", "type": "Pillar", "name": "Big pillar",
                     "properties": {"toc_number": "2", "summary": "Pillar.", "anchor_id": ""}},
                    {"id": "prod-bigquery", "type": "GoogleCloudProduct", "name": "BigQuery",
                     "properties": {"summary": "Warehouse.", "aliases": []}},
                    {"id": "", "type": "Section", "name": "Broken"},
                ],
                "relationships": [
                    {"source": "sec-0", "target": "sec-2", "type": "HAS_PILLAR", "properties": {}},
                    {"source": "sec-2", "target": "sec-2.2", "type": "HAS_PRINCIPLE"},
                    {"source": "sec-2", "target": "prod-unknown", "type": "RECOMMENDS_PRODUCT"},
                    {"source": "sec-2", "target": "prod-bigquery", "type": "recommends"},
                ],
            },
            {
                "nodes": [
                    {"id": "sec-2.2", "type": "Principle", "name": "Second principle",
                     "properties": {"summary": "Second.", "full_text": "word"}},
                    {"id": "prod-bigquery", "type": "GoogleCloudProduct", "name": "BigQuery",
                     "properties": {"summary": "Other summary.", "cli_command": None,
                                    "context": "Analytics"}},
                ],
                "relationships": [
                    {"source": "sec-2.2", "target": "prod-bigquery", "type": "RECOMMENDS_PRODUCT",
                     "properties": {"context": "Use for analytics."}},
                    {"source": "sec-2", "target": "sec-2.2", "type": "HAS_PRINCIPLE"},
                ],
            },
        ]
        self.calls = []

    def fake_generate(self, contents, **kwargs):
        self.calls.append((contents, kwargs))
        return self.responses[len(self.calls) - 1], {"total_tokens": 10}

    def extract(self):
        return extract_section(
            self.section_plan,
            prompt_template="Schema for {{DOCUMENT_FILENAME}} and {{TARGET_SCOPE}}.",
            toc=self.toc,
            toc_text=TOC_TEXT,
            document_name="test_doc.html",
            model="test-model",
            generate=self.fake_generate,
        )

    def test_one_call_per_chunk_with_scope_toc_and_html(self) -> None:
        self.extract()
        self.assertEqual(len(self.calls), 2)
        contents, kwargs = self.calls[1]
        self.assertIn("Target Scope: 2.2 Second principle", contents)
        self.assertIn("<FULL_TOC>\n0. Test Framework", contents)
        self.assertIn("<td>BigQuery</td>", contents)
        self.assertEqual(kwargs["model"], "test-model")
        self.assertEqual(kwargs["max_output_tokens"], kg_extraction.MAX_OUTPUT_TOKENS)
        self.assertEqual(kwargs["system_instruction"], "Schema for test_doc.html and 2.2 Second principle.")

    def test_merges_parts_and_drops_empty_and_invalid_records(self) -> None:
        graph = self.extract()
        nodes = {node["id"]: node for node in graph["nodes"]}
        self.assertEqual(list(nodes), ["sec-2", "prod-bigquery", "sec-2.2"])
        self.assertNotIn("anchor_id", nodes["sec-2"]["properties"])
        # The first summary wins and later parts only fill in missing keys.
        self.assertEqual(nodes["prod-bigquery"]["properties"],
                         {"summary": "Warehouse.", "context": "Analytics"})

        relationships = {(r["source"], r["type"], r["target"]): r for r in graph["relationships"]}
        self.assertEqual(set(relationships), {
            ("sec-0", "HAS_PILLAR", "sec-2"),
            ("sec-2", "HAS_PRINCIPLE", "sec-2.2"),
            ("sec-2.2", "RECOMMENDS_PRODUCT", "prod-bigquery"),
        })
        self.assertNotIn("properties", relationships[("sec-0", "HAS_PILLAR", "sec-2")])

        metadata = graph["metadata"]
        self.assertEqual(metadata["source_document"], "test_doc.html")
        self.assertEqual(metadata["extraction_scope"], "2. Framework: Big pillar")
        self.assertEqual(metadata["schema_version"], kg_extraction.SCHEMA_VERSION)
        self.assertEqual(metadata["external_references"], ["sec-0"])
        self.assertEqual(metadata["token_usage"], {"total_tokens": 20})
        self.assertEqual(len(metadata["extraction_parts"]), 2)
        self.assertEqual(len(metadata["validation_warnings"]), 3)

    def test_saved_parts_are_reused_after_a_failure(self) -> None:
        checkpoints = Path(self.enterContext(tempfile.TemporaryDirectory())) / "parts"
        expected = self.extract()

        def fail_second_call(contents, **kwargs):
            if self.calls:
                raise gemini_client.GeminiUnavailableError("overloaded")
            return self.fake_generate(contents, **kwargs)

        self.calls = []
        with self.assertRaises(gemini_client.GeminiUnavailableError):
            self.extract_with(fail_second_call, checkpoint_dir=checkpoints)
        saved = list(checkpoints.glob("part-*.json"))
        self.assertEqual([path.name[:8] for path in saved], ["part-01-"])
        self.assertEqual(json.loads(saved[0].read_text(encoding="utf-8"))["payload"], self.responses[0])

        # The rerun only calls Gemini for the missing part and gives the same graph.
        self.calls = [None]
        graph = self.extract_with(self.fake_generate, checkpoint_dir=checkpoints)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(graph["nodes"], expected["nodes"])
        self.assertEqual(graph["relationships"], expected["relationships"])
        self.assertEqual(graph["metadata"]["token_usage"], {"total_tokens": 20})

    def test_saved_parts_are_ignored_without_resume_or_with_another_model(self) -> None:
        checkpoints = Path(self.enterContext(tempfile.TemporaryDirectory())) / "parts"
        self.extract_with(self.fake_generate, checkpoint_dir=checkpoints)
        self.calls = []
        self.extract_with(self.fake_generate, checkpoint_dir=checkpoints, reuse_checkpoints=False)
        self.assertEqual(len(self.calls), 2)
        self.calls = []
        self.extract_with(self.fake_generate, checkpoint_dir=checkpoints, model="other-model")
        self.assertEqual(len(self.calls), 2)

    def test_unreadable_saved_parts_are_extracted_again(self) -> None:
        checkpoints = Path(self.enterContext(tempfile.TemporaryDirectory())) / "parts"
        self.extract_with(self.fake_generate, checkpoint_dir=checkpoints)
        for path in checkpoints.glob("part-*.json"):
            path.write_text("{broken", encoding="utf-8")
        self.calls = []
        self.extract_with(self.fake_generate, checkpoint_dir=checkpoints)
        self.assertEqual(len(self.calls), 2)

    def test_invalid_responses_are_not_saved(self) -> None:
        checkpoints = Path(self.enterContext(tempfile.TemporaryDirectory())) / "parts"
        self.responses[0] = {"nodes": []}
        with self.assertRaises(ValueError):
            self.extract_with(self.fake_generate, checkpoint_dir=checkpoints)
        self.assertEqual(list(checkpoints.glob("*")), [])

    def extract_with(self, generate, model="test-model", **options):
        return extract_section(
            self.section_plan,
            prompt_template="Schema for {{DOCUMENT_FILENAME}} and {{TARGET_SCOPE}}.",
            toc=self.toc,
            toc_text=TOC_TEXT,
            document_name="test_doc.html",
            model=model,
            generate=generate,
            **options,
        )

    def test_rejects_responses_without_graph_arrays(self) -> None:
        self.responses[0] = {"nodes": []}
        with self.assertRaisesRegex(ValueError, "'nodes' and 'relationships'"):
            self.extract()


class MainTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)
        self.root = Path(temporary_directory.name)
        (self.root / "test_doc.html").write_text(HTML, encoding="utf-8")
        (self.root / "toc.txt").write_text(TOC_TEXT, encoding="utf-8")
        (self.root / "prompt.md").write_text("# Role\nExtract.\n# Execution Input\nold", encoding="utf-8")
        self.output_dir = self.root / "processed"

    def run_main(self, *arguments: str) -> int:
        self.stderr = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(self.stderr):
            return kg_extraction.main([
                "--html", str(self.root / "test_doc.html"),
                "--toc", str(self.root / "toc.txt"),
                "--prompt", str(self.root / "prompt.md"),
                "--output-dir", str(self.output_dir),
                *arguments,
            ])

    def test_dry_run_makes_no_gemini_calls_and_writes_nothing(self) -> None:
        with patch.object(gemini_client, "generate_json") as generate:
            self.assertEqual(self.run_main("--all", "--dry-run"), 0)
        generate.assert_not_called()
        self.assertFalse(self.output_dir.exists())

    def test_extracts_selected_sections_and_skips_existing_files(self) -> None:
        response = ({"nodes": [{"id": "sec-1", "type": "Section", "name": "Overview",
                                "properties": {"summary": "Overview."}}],
                     "relationships": []}, {"total_tokens": 5})
        with patch.object(gemini_client, "generate_json", return_value=response) as generate:
            self.assertEqual(self.run_main("--sections", "1", "--model", "test-model"), 0)
            output = self.output_dir / "test_doc_01_overview.json"
            graph = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(graph["nodes"][0]["id"], "sec-1")
            self.assertEqual(graph["metadata"]["model"], "test-model")

            self.assertEqual(self.run_main("--sections", "1", "--model", "test-model"), 0)
            self.assertEqual(generate.call_count, 1)
            self.assertEqual(self.run_main("--sections", "1", "--model", "test-model", "--overwrite"), 0)
            self.assertEqual(generate.call_count, 2)

    def test_failed_section_returns_error_without_writing(self) -> None:
        with patch.object(gemini_client, "generate_json", side_effect=ValueError("truncated")):
            self.assertEqual(self.run_main("--sections", "1", "--model", "m"), 1)
        self.assertFalse((self.output_dir / "test_doc_01_overview.json").exists())

    def test_unavailable_model_stops_the_run_and_prints_resume_command(self) -> None:
        unavailable = gemini_client.GeminiUnavailableError("Gemini model m is unavailable")
        with patch.object(gemini_client, "generate_json", side_effect=unavailable) as generate:
            self.assertEqual(self.run_main("--sections", "1", "2", "--model", "m"), 1)
        self.assertEqual(generate.call_count, 1)
        message = self.stderr.getvalue()
        self.assertIn("Not attempted: 2.", message)
        self.assertIn("--sections 1 2", message)
        self.assertNotIn("Traceback", message)

    def test_resumes_a_split_section_from_saved_parts(self) -> None:
        response = ({"nodes": [{"id": "sec-2", "type": "Pillar", "name": "Big pillar",
                                "properties": {"summary": "Pillar."}}],
                     "relationships": []}, {"total_tokens": 5})
        options = ("--sections", "2", "--model", "m", "--max-chunk-chars", "320")
        partial = self.output_dir / ".partial"
        with patch.object(gemini_client, "generate_json",
                          side_effect=[response, gemini_client.GeminiUnavailableError("busy")]):
            self.assertEqual(self.run_main(*options), 1)
        self.assertIn("1 completed part(s) are saved", self.stderr.getvalue())
        self.assertEqual(len(list(partial.rglob("part-*.json"))), 1)

        with patch.object(gemini_client, "generate_json", return_value=response) as generate:
            self.assertEqual(self.run_main(*options), 0)
        self.assertEqual(generate.call_count, 1)
        self.assertTrue((self.output_dir / "test_doc_02_big_pillar.json").is_file())
        self.assertFalse(partial.exists())

    def test_passes_retry_options_to_gemini(self) -> None:
        response = ({"nodes": [], "relationships": []}, {})
        with patch.object(gemini_client, "generate_json", return_value=response) as generate:
            self.run_main("--sections", "1", "--model", "m", "--max-attempts", "9", "--retry-delay", "3")
        self.assertEqual(generate.call_args.kwargs["retry_policy"],
                         gemini_client.RetryPolicy(9, 3.0, kg_extraction.MAX_RETRY_DELAY_SECONDS))

    def test_requires_a_scope_option(self) -> None:
        with self.assertRaises(SystemExit), redirect_stdout(io.StringIO()), \
                patch("sys.stderr", io.StringIO()):
            kg_extraction.main([])


if __name__ == "__main__":
    unittest.main()
