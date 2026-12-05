"""Tests for HTML architecture document parsing and safe file loading."""

import tempfile
import unittest
from pathlib import Path

from archguard.ingestion.html_document import load_html, parse_html
from tests.helpers import SAMPLES, SIMPLE_HTML, simple_document


class ParseHtmlTests(unittest.TestCase):
    def test_splits_sections_by_heading_and_keeps_ids(self) -> None:
        document = simple_document()
        self.assertEqual(document.title, "Sample Architecture")
        self.assertEqual(
            [section.section_id for section in document.sections],
            ["top", "security", "reliability"],
        )
        self.assertEqual(document.sections[1].level, 2)

    def test_tables_and_image_alt_text_become_text(self) -> None:
        document = simple_document()
        self.assertIn("Cloud KMS | Keys", document.sections[1].text)
        self.assertIn("[Diagram: Multi-region deployment diagram]", document.sections[2].text)

    def test_drops_script_and_navigation(self) -> None:
        document = simple_document()
        self.assertNotIn("var x", document.full_text)
        self.assertNotIn("Home | About", document.full_text)

    def test_document_id_is_stable_for_same_content(self) -> None:
        self.assertEqual(parse_html(SIMPLE_HTML).document_id, parse_html(SIMPLE_HTML).document_id)
        self.assertNotEqual(
            parse_html(SIMPLE_HTML).document_id,
            parse_html(SIMPLE_HTML.replace("CMEK", "Cloud KMS")).document_id,
        )

    def test_duplicate_headings_get_unique_ids(self) -> None:
        document = parse_html("<h2>Notes</h2><p>a</p><h2>Notes</h2><p>b</p>")
        self.assertEqual([s.section_id for s in document.sections], ["notes", "notes-2"])

    def test_rejects_empty_and_oversized_documents(self) -> None:
        with self.assertRaisesRegex(ValueError, "non-empty"):
            parse_html("   ")
        with self.assertRaisesRegex(ValueError, "No text"):
            parse_html("<html><body><script>x</script></body></html>")
        with self.assertRaisesRegex(ValueError, "exceeds the limit"):
            parse_html(SIMPLE_HTML, max_chars=10)

    def test_to_dict_omits_text_by_default(self) -> None:
        data = simple_document().to_dict()
        self.assertNotIn("text", data["sections"][0])
        self.assertIn("text", simple_document().to_dict(include_text=True)["sections"][0])

    def test_all_samples_parse(self) -> None:
        for path in sorted(SAMPLES.glob("*.html")):
            with self.subTest(path=path.name):
                document = parse_html(path.read_text(encoding="utf-8"))
                self.assertGreater(len(document.sections), 5)


class LoadHtmlTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.root = Path(self.temporary_directory.name) / "docs"
        self.root.mkdir()
        (self.root / "doc.html").write_text("<h1>Doc</h1>", encoding="utf-8")
        (self.root / "notes.txt").write_text("text", encoding="utf-8")
        (Path(self.temporary_directory.name) / "secret.html").write_text("<h1>x</h1>", encoding="utf-8")

    def test_reads_relative_and_absolute_paths_inside_root(self) -> None:
        self.assertIn("Doc", load_html(Path("doc.html"), document_root=self.root))
        self.assertIn("Doc", load_html(self.root / "doc.html", document_root=self.root))

    def test_rejects_path_traversal_outside_root(self) -> None:
        with self.assertRaisesRegex(ValueError, "outside the allowed document root"):
            load_html(Path("../secret.html"), document_root=self.root)
        with self.assertRaisesRegex(ValueError, "outside the allowed document root"):
            load_html(Path("/etc/passwd"), document_root=self.root)

    def test_rejects_missing_and_non_html_files(self) -> None:
        with self.assertRaisesRegex(ValueError, "does not exist"):
            load_html(Path("missing.html"), document_root=self.root)
        with self.assertRaisesRegex(ValueError, "must be an .html"):
            load_html(Path("notes.txt"), document_root=self.root)


if __name__ == "__main__":
    unittest.main()
