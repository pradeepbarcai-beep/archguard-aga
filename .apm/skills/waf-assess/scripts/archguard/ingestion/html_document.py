"""Parse input HTML architecture documents into sections for assessment."""

import argparse
import hashlib
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from bs4 import BeautifulSoup, NavigableString, Tag

from archguard.config.settings import get_assessment_settings


# Elements that never carry architecture content.
_NOISE_TAGS = ("script", "style", "noscript", "nav", "header", "footer", "template")
_HEADING_TAGS = ("h1", "h2", "h3", "h4")
_BLOCK_TAGS = {
    "p", "li", "td", "th", "tr", "pre", "blockquote", "figcaption", "dt", "dd",
    "div", "section", "article", "table", "ul", "ol", "figure", "br",
}
_WHITESPACE = re.compile(r"\s+")
_SLUG_INVALID = re.compile(r"[^a-z0-9]+")
_INTRO_SECTION_ID = "introduction"


@dataclass(frozen=True)
class DocumentSection:
    """One heading-delimited part of an architecture document."""

    section_id: str
    title: str
    level: int
    text: str


@dataclass(frozen=True)
class ParsedDocument:
    """A parsed architecture document ready for scoring."""

    document_id: str
    title: str
    source: Optional[str]
    sections: Tuple[DocumentSection, ...]
    full_text: str

    def to_dict(self, include_text: bool = False) -> Dict[str, Any]:
        """Return a JSON-serializable summary; section text is opt-in to keep it small."""
        sections: List[Dict[str, Any]] = []
        for section in self.sections:
            item: Dict[str, Any] = {
                "section_id": section.section_id,
                "title": section.title,
                "level": section.level,
                "chars": len(section.text),
            }
            if include_text:
                item["text"] = section.text
            sections.append(item)
        return {
            "document_id": self.document_id,
            "title": self.title,
            "source": self.source,
            "total_chars": len(self.full_text),
            "sections": sections,
        }


def parse_html(
    html: str,
    source: Optional[str] = None,
    *,
    max_chars: Optional[int] = None,
) -> ParsedDocument:
    """Split an HTML document into heading-delimited sections.

    Tables become ``cell | cell`` rows, and image alt text and figure captions
    are kept because diagrams often carry architecture details.
    """
    if not isinstance(html, str) or not html.strip():
        raise ValueError("HTML content must be a non-empty string.")

    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(_NOISE_TAGS):
        tag.decompose()
    _inline_tables_and_images(soup)

    title = _document_title(soup)
    sections = _split_sections(soup.body or soup)
    full_text = "\n\n".join(
        f"{section.title}\n{section.text}".strip() for section in sections
    ).strip()
    if not full_text:
        raise ValueError("No text could be extracted from the HTML document.")

    limit = max_chars if max_chars is not None else get_assessment_settings().max_document_chars
    if len(full_text) > limit:
        raise ValueError(
            f"Document text has {len(full_text)} characters, which exceeds the "
            f"limit of {limit} (ARCHGUARD_MAX_DOC_CHARS)."
        )

    # The ID is derived from content so re-ingesting the same document reuses
    # cached assessments.
    document_id = hashlib.sha256(full_text.encode("utf-8")).hexdigest()[:16]
    return ParsedDocument(
        document_id=document_id,
        title=title,
        source=source,
        sections=tuple(sections),
        full_text=full_text,
    )


def load_html(path: Path, document_root: Optional[Path] = None) -> str:
    """Read an HTML file that must be located inside the document root.

    The root restriction prevents path traversal once this function is exposed
    as an agent or MCP tool.
    """
    root = (document_root or get_assessment_settings().document_root).resolve()
    resolved = Path(path)
    if not resolved.is_absolute():
        # Relative paths are interpreted against the document root first.
        resolved = root / resolved
    resolved = resolved.resolve()

    if not resolved.is_relative_to(root):
        raise ValueError(
            f"Path '{path}' is outside the allowed document root '{root}'."
        )
    if not resolved.is_file():
        raise ValueError(f"Document '{path}' does not exist.")
    if resolved.suffix.lower() not in (".html", ".htm"):
        raise ValueError(f"Document '{path}' must be an .html or .htm file.")
    return resolved.read_text(encoding="utf-8", errors="replace")


def _document_title(soup: BeautifulSoup) -> str:
    if soup.title and soup.title.get_text(strip=True):
        return _normalize(soup.title.get_text())
    first_heading = soup.find(_HEADING_TAGS)
    return _normalize(first_heading.get_text()) if first_heading else "Untitled document"


def _inline_tables_and_images(soup: BeautifulSoup) -> None:
    """Replace tables and images with plain-text equivalents in place."""
    for table in soup.find_all("table"):
        rows = []
        for row in table.find_all("tr"):
            cells = [_normalize(cell.get_text(" ")) for cell in row.find_all(("th", "td"))]
            if any(cells):
                rows.append(" | ".join(cells))
        caption = table.find("caption")
        if caption:
            rows.insert(0, f"Table: {_normalize(caption.get_text(' '))}")
        replacement = soup.new_tag("div")
        for row_text in rows:
            line = soup.new_tag("p")
            line.string = row_text
            replacement.append(line)
        table.replace_with(replacement)

    for image in soup.find_all("img"):
        alt = _normalize(image.get("alt", ""))
        if alt:
            image.replace_with(NavigableString(f" [Diagram: {alt}] "))
        else:
            image.decompose()


def _split_sections(root: Tag) -> List[DocumentSection]:
    """Walk the document in order and start a new section at every heading."""
    sections: List[DocumentSection] = []
    used_ids: Dict[str, int] = {}
    current_id, current_title, current_level = _INTRO_SECTION_ID, "Introduction", 0
    buffer: List[str] = []

    def flush() -> None:
        text = _join_blocks(buffer)
        if text or current_level > 0:
            sections.append(
                DocumentSection(current_id, current_title, current_level, text)
            )
        buffer.clear()

    for element in root.descendants:
        if isinstance(element, Tag) and element.name in _HEADING_TAGS:
            flush()
            current_title = _normalize(element.get_text(" "))
            current_level = int(element.name[1])
            current_id = _unique_id(
                element.get("id") or _slugify(current_title), used_ids
            )
        elif isinstance(element, NavigableString):
            # Skip heading text (already captured as the title) and comments.
            if element.find_parent(_HEADING_TAGS) or type(element) is not NavigableString:
                continue
            buffer.append(str(element))
        elif isinstance(element, Tag) and element.name in _BLOCK_TAGS:
            buffer.append("\n")
    flush()
    return sections


def _join_blocks(parts: Sequence[str]) -> str:
    lines = (_normalize(line) for line in "".join(parts).split("\n"))
    return "\n".join(line for line in lines if line)


def _unique_id(candidate: str, used_ids: Dict[str, int]) -> str:
    base = _slugify(candidate) or "section"
    count = used_ids.get(base, 0)
    used_ids[base] = count + 1
    return base if count == 0 else f"{base}-{count + 1}"


def _slugify(value: str) -> str:
    return _SLUG_INVALID.sub("-", value.lower()).strip("-")


def _normalize(value: str) -> str:
    return _WHITESPACE.sub(" ", value).strip()


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html_path", type=Path, help="Path to the HTML document.")
    arguments = parser.parse_args(argv)

    try:
        document = parse_html(
            arguments.html_path.read_text(encoding="utf-8"),
            source=str(arguments.html_path),
        )
    except (OSError, ValueError) as error:
        print(f"Could not parse document: {error}", file=sys.stderr)
        return 1

    # Print an indented outline; useful to check how a document is sectioned.
    print(f"{document.title} (document_id={document.document_id})")
    for section in document.sections:
        indent = "  " * max(section.level - 1, 0)
        print(f"{indent}- [{section.section_id}] {section.title} ({len(section.text)} chars)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["DocumentSection", "ParsedDocument", "load_html", "main", "parse_html"]
