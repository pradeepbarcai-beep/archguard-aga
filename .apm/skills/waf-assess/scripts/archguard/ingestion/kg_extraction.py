"""Extract the Well-Architected Framework knowledge graph from HTML with Gemini.

Every top-level Table of Contents section is extracted with the prompt in
``waf-knowledge-graph/references/kg-extraction-prompt.md`` and saved to its own file,
``<output-dir>/<html-stem>_<NN>_<section-slug>.json``. A section that is too
large for one Gemini response is split along its subsection boundaries into
parts. Each part is extracted separately, and the parts are merged into the
section file.

Each successful part response is saved under ``<output-dir>/.partial/``
until its section file is written. When a run fails (for example because the
model is overloaded), running the same command again reuses the saved parts.
"""

import argparse
import copy
import hashlib
import json
import logging
import re
import shutil
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from bs4 import BeautifulSoup, Comment, Tag

from archguard.config.settings import get_llm_settings
from ..scoring import gemini_client


logger = logging.getLogger(__name__)

SCHEMA_VERSION = "2.1-neo4j-graphrag"
# The ToC and prompt are shipped with the waf-knowledge-graph skill (a sibling
# of the waf-assess skill that holds this package); the HTML and output paths
# are relative to the workspace (the current working directory).
_KG_SKILL_REFERENCES = Path(__file__).resolve().parents[4] / "waf-knowledge-graph" / "references"
DEFAULT_HTML_PATH = Path("data/architecture-documents/gcp_well_architected_framework.html")
DEFAULT_TOC_PATH = _KG_SKILL_REFERENCES / "gcp_waf_toc.txt"
DEFAULT_PROMPT_PATH = _KG_SKILL_REFERENCES / "kg-extraction-prompt.md"
DEFAULT_OUTPUT_DIR = Path("data/processed")
# Text characters per Gemini call. The output repeats the prose verbatim in
# full_text and adds structure, so this keeps responses well below the limit.
DEFAULT_MAX_CHUNK_CHARS = 30_000
MAX_OUTPUT_TOKENS = 65_536
# Extraction calls are long and few, so they wait longer for an overloaded model.
DEFAULT_MAX_ATTEMPTS = 6
DEFAULT_RETRY_DELAY_SECONDS = 5.0
MAX_RETRY_DELAY_SECONDS = 120.0
_CHECKPOINT_ROOT = ".partial"

_TOC_LINE = re.compile(r"(\d+(?:\.\d+)*)\.?\s+(\S.*)\Z")
_EXECUTION_INPUT_HEADING = re.compile(r"^# Execution Input\s*$", re.MULTILINE)
_RELATIONSHIP_TYPE = re.compile(r"[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*\Z")
_SLUG_INVALID = re.compile(r"[^a-z0-9]+")
_WHITESPACE = re.compile(r"\s+")
_BLANK_LINES = re.compile(r"\n(?:[ \t]*\n){2,}")
_ROOT_NUMBER = "0"
_NOISE_TAGS = ("script", "style", "noscript", "template")
_NOISE_LINK_CLASSES = ["toc-back", "fnback"]
_KEEP_ATTRIBUTES = {
    "id", "href", "src", "alt", "title", "colspan", "rowspan", "scope",
    "data-node-type", "data-number",
}

_EXECUTION_INPUT = """# Execution Input
Target Document: {document}
Target Scope: {scope}

# Scope Rules
- The HTML content below is the complete content of the target scope. Extract only this content.
- Use `sec-<toc_number>` as the `id` of every structural node (for example `sec-4.4.3.1`). The root Framework node is `sec-0`.
- Give domain entity nodes stable, name-based kebab-case IDs with a type prefix (for example `prod-cloud-monitoring`, `skill-google-cloud-waf-security`, `focus-workforce`, `metric-slo`, `persona-sre`), so the same entity gets the same ID in every scope.
- Link each top structural node in this scope to its parent structural node in the ToC, and link parent nodes to child sections that are extracted in other scopes, using their `sec-<toc_number>` IDs. These are the only relationships that can reference nodes that are not in `nodes`.

<FULL_TOC>
{toc}
</FULL_TOC>

<HTML_CONTENT>
{html}
</HTML_CONTENT>
"""

Generate = Callable[..., Tuple[Any, Dict[str, int]]]


@dataclass(frozen=True)
class TocEntry:
    """One numbered Table of Contents entry."""

    number: str
    title: str

    @property
    def level(self) -> int:
        return self.number.count(".") + 1

    @property
    def node_id(self) -> str:
        return f"sec-{self.number}"


@dataclass(frozen=True)
class ExtractionChunk:
    """The HTML sent to Gemini in one extraction call."""

    scope: str
    html: str
    text_chars: int


@dataclass(frozen=True)
class SectionPlan:
    """The extraction calls and output file for one top-level section."""

    entry: TocEntry
    output_path: Path
    chunks: Tuple[ExtractionChunk, ...]


def parse_toc(text: str) -> Tuple[TocEntry, ...]:
    """Parse ToC lines such as ``4. Title`` or ``  4.4.3.1 Title``."""
    entries: List[TocEntry] = []
    seen = set()
    for line_number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        match = _TOC_LINE.fullmatch(line.strip())
        if not match:
            raise ValueError(f"ToC line {line_number} is not a numbered entry: {line.strip()!r}")
        number, title = match.group(1), _normalize(match.group(2))
        if number in seen:
            raise ValueError(f"ToC line {line_number} duplicates section number {number}.")
        seen.add(number)
        entries.append(TocEntry(number, title))
    if not entries:
        raise ValueError("The ToC contains no entries.")
    return tuple(entries)


def load_prompt_template(text: str) -> str:
    """Return the prompt without its ``# Execution Input`` part, which is generated per call."""
    match = _EXECUTION_INPUT_HEADING.search(text)
    if not match:
        raise ValueError("The extraction prompt must contain a '# Execution Input' heading.")
    return text[:match.start()].rstrip()


def output_filename(html_name: str, entry: TocEntry) -> str:
    """Build ``<html-stem>_<NN>_<slug>.json``; a 'Framework:' title prefix is dropped."""
    title = entry.title.split(":", 1)[-1]
    slug = _SLUG_INVALID.sub("_", title.lower()).strip("_")
    return f"{Path(html_name).stem}_{int(entry.number):02d}_{slug}.json"


def plan_extraction(
    html: str,
    toc: Sequence[TocEntry],
    *,
    html_name: str,
    output_dir: Path,
    sections: Optional[Sequence[str]] = None,
    max_chunk_chars: int = DEFAULT_MAX_CHUNK_CHARS,
) -> List[SectionPlan]:
    """Split the requested top-level sections (all when ``sections`` is None) into chunks."""
    if max_chunk_chars < 1:
        raise ValueError("max_chunk_chars must be a positive integer.")
    top_level = {entry.number: entry for entry in toc if entry.level == 1}
    requested = list(top_level) if sections is None else [_top_number(value) for value in sections]
    unknown = [number for number in requested if number not in top_level]
    if unknown:
        raise ValueError(
            f"Unknown top-level section(s) {', '.join(unknown)}; "
            f"available: {', '.join(top_level)}."
        )

    html_sections = _html_sections(BeautifulSoup(html, "html.parser"))
    titles = {entry.number: entry.title for entry in toc}
    plans = []
    for number in dict.fromkeys(requested):
        entry = top_level[number]
        element = html_sections.get(number)
        if element is None:
            raise ValueError(f"The HTML has no <section> for ToC entry {number} ({entry.title}).")
        # The root section's subsections are the other top-level sections.
        units = _units(element, entry.number, entry.title, titles, max_chunk_chars,
                       recurse=number != _ROOT_NUMBER)
        plans.append(SectionPlan(
            entry=entry,
            output_path=Path(output_dir) / output_filename(html_name, entry),
            chunks=tuple(_pack(units, max_chunk_chars)),
        ))
    return plans


def build_execution_input(document_name: str, scope: str, toc_text: str, html: str) -> str:
    """Build the per-call ``# Execution Input`` part of the prompt."""
    return _EXECUTION_INPUT.format(
        document=document_name, scope=scope, toc=toc_text.strip(), html=html
    )


def extract_section(
    plan: SectionPlan,
    *,
    prompt_template: str,
    toc: Sequence[TocEntry],
    toc_text: str,
    document_name: str,
    model: str,
    generate: Optional[Generate] = None,
    checkpoint_dir: Optional[Path] = None,
    reuse_checkpoints: bool = True,
    retry_policy: Optional[gemini_client.RetryPolicy] = None,
) -> Dict[str, Any]:
    """Run one Gemini call per chunk and merge the results into one graph document.

    With ``checkpoint_dir``, every successful part response is saved there
    before the next call. A later run with the same model, prompt and input
    reuses the saved parts, so only the failed and remaining parts call
    Gemini again.
    """
    warnings: List[str] = []
    parts = []
    usages = []
    for index, chunk in enumerate(plan.chunks, start=1):
        context = f"section {plan.entry.number} part {index}"
        system_instruction = (
            prompt_template.replace("{{DOCUMENT_FILENAME}}", document_name)
            .replace("{{TARGET_SCOPE}}", chunk.scope)
        )
        contents = build_execution_input(document_name, chunk.scope, toc_text, chunk.html)
        checkpoint = (
            checkpoint_dir / f"part-{index:02d}-{_checkpoint_key(model, system_instruction, contents)}.json"
            if checkpoint_dir is not None else None
        )

        saved = _load_checkpoint(checkpoint, context) if checkpoint and reuse_checkpoints else None
        if saved is not None:
            logger.info("Section %s part %d/%d: reusing the saved result %s.",
                        plan.entry.number, index, len(plan.chunks), checkpoint.name)
            payload, usage = saved
            part = normalize_graph(payload, context, warnings)
        else:
            logger.info("Section %s part %d/%d: %s (%d chars).", plan.entry.number, index,
                        len(plan.chunks), chunk.scope, chunk.text_chars)
            started = time.monotonic()
            # Resolved at call time so patching ``gemini_client`` works in tests.
            payload, usage = (generate or gemini_client.generate_json)(
                contents,
                model=model,
                system_instruction=system_instruction,
                max_output_tokens=MAX_OUTPUT_TOKENS,
                retry_policy=retry_policy or gemini_client.DEFAULT_RETRY_POLICY,
            )
            logger.info("Section %s part %d/%d: received %d output tokens in %.0fs.", plan.entry.number,
                        index, len(plan.chunks), (usage or {}).get("output_tokens", 0),
                        time.monotonic() - started)
            # Validate before saving so an unusable response is never reused.
            part = normalize_graph(payload, context, warnings)
            if checkpoint is not None:
                _write_json(checkpoint, {
                    "toc_number": plan.entry.number,
                    "part": index,
                    "scope": chunk.scope,
                    "model": model,
                    "token_usage": usage,
                    "payload": payload,
                })
        parts.append(part)
        usages.append(usage)

    nodes, relationships, external = merge_graphs(
        parts, {entry.node_id for entry in toc}, warnings
    )
    metadata: Dict[str, Any] = {
        "source_document": document_name,
        "extraction_scope": f"{plan.entry.number}. {plan.entry.title}",
        "schema_version": SCHEMA_VERSION,
        "toc_number": plan.entry.number,
        "model": model,
        "extraction_parts": [chunk.scope for chunk in plan.chunks],
        "token_usage": gemini_client.merge_usage(*usages),
    }
    if external:
        metadata["external_references"] = external
    if warnings:
        metadata["validation_warnings"] = warnings
    return {"metadata": metadata, "nodes": nodes, "relationships": relationships}


def normalize_graph(
    payload: Any, context: str, warnings: List[str]
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Check one model response, drop invalid records, and remove empty property values."""
    if not isinstance(payload, dict):
        raise ValueError(f"{context}: the response must be a JSON object.")
    raw_nodes, raw_relationships = payload.get("nodes"), payload.get("relationships")
    if not isinstance(raw_nodes, list) or not isinstance(raw_relationships, list):
        raise ValueError(f"{context}: the response must contain 'nodes' and 'relationships' arrays.")

    nodes = []
    for index, node in enumerate(raw_nodes):
        record = _record(node, ("id", "type", "name"), f"{context}: nodes[{index}]", warnings)
        if record is not None:
            record["properties"] = _sparse(node.get("properties")) or {}
            nodes.append(record)

    relationships = []
    for index, relationship in enumerate(raw_relationships):
        where = f"{context}: relationships[{index}]"
        record = _record(relationship, ("source", "target", "type"), where, warnings)
        if record is None:
            continue
        if not _RELATIONSHIP_TYPE.fullmatch(record["type"]):
            _warn(warnings, f"{where} dropped: type {record['type']!r} is not SCREAMING_SNAKE_CASE.")
            continue
        properties = _sparse(relationship.get("properties"))
        if properties:
            record["properties"] = properties
        relationships.append(record)
    return nodes, relationships


def merge_graphs(
    parts: Sequence[Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]],
    external_ids: Sequence[str],
    warnings: List[str],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[str]]:
    """Merge part graphs; the first value of a property wins and later parts fill gaps.

    Relationship endpoints must be nodes of the merged graph or ToC
    structural IDs, which other section files define. The latter are
    returned as external references.
    """
    nodes: Dict[str, Dict[str, Any]] = {}
    relationships: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    for part_nodes, part_relationships in parts:
        for node in part_nodes:
            existing = nodes.get(node["id"])
            if existing is None:
                nodes[node["id"]] = copy.deepcopy(node)
                continue
            if existing["type"] != node["type"]:
                _warn(warnings, f"Node {node['id']} has types {existing['type']} and "
                                f"{node['type']}; kept {existing['type']}.")
            _fill(existing.setdefault("properties", {}), node["properties"])
        for relationship in part_relationships:
            key = (relationship["source"], relationship["type"], relationship["target"])
            existing = relationships.get(key)
            if existing is None:
                relationships[key] = copy.deepcopy(relationship)
            elif relationship.get("properties"):
                _fill(existing.setdefault("properties", {}), relationship["properties"])

    allowed_external = set(external_ids)
    external = set()
    kept = []
    for relationship in relationships.values():
        missing = [
            endpoint for endpoint in (relationship["source"], relationship["target"])
            if endpoint not in nodes
        ]
        if any(endpoint not in allowed_external for endpoint in missing):
            _warn(warnings, f"Relationship {relationship['source']} -[{relationship['type']}]-> "
                            f"{relationship['target']} dropped: unknown node(s) {', '.join(missing)}.")
            continue
        external.update(missing)
        kept.append(relationship)
    return list(nodes.values()), kept, sorted(external)


def write_graph(path: Path, graph: Mapping[str, Any]) -> None:
    """Write the graph JSON through a temporary file so a failed write leaves no partial file."""
    _write_json(path, graph)


def checkpoint_dir_for(output_path: Path) -> Path:
    """Directory holding the saved part responses of one section output file."""
    return output_path.parent / _CHECKPOINT_ROOT / output_path.stem


def remove_checkpoints(output_path: Path) -> None:
    """Delete a section's saved parts once its output file has been written."""
    directory = checkpoint_dir_for(output_path)
    if directory.is_dir():
        shutil.rmtree(directory)
    try:
        directory.parent.rmdir()  # Only succeeds when no other section has saved parts.
    except OSError:
        pass


def _checkpoint_key(model: str, system_instruction: str, contents: str) -> str:
    # Any change to the model, prompt, ToC or HTML of a part invalidates its saved result.
    digest = hashlib.sha256()
    for value in (model, system_instruction, contents):
        digest.update(value.encode("utf-8") + b"\x1e")
    return digest.hexdigest()[:16]


def _load_checkpoint(path: Path, context: str) -> Optional[Tuple[Any, Dict[str, int]]]:
    if not path.is_file():
        return None
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        normalize_graph(saved["payload"], context, [])
    except (OSError, ValueError, KeyError, TypeError) as error:
        logger.warning("Ignoring unreadable saved part %s: %s", path, error)
        return None
    usage = saved.get("token_usage")
    return saved["payload"], usage if isinstance(usage, dict) else {}


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def _html_sections(soup: BeautifulSoup) -> Dict[str, Tag]:
    sections: Dict[str, Tag] = {}
    for element in soup.find_all("section"):
        number = element.get("data-number")
        if number:
            sections.setdefault(number.strip(), element)
        elif element.get("data-node-type") == "Framework":
            sections.setdefault(_ROOT_NUMBER, element)
    return sections


@dataclass(frozen=True)
class _Unit:
    scope: str
    html: str
    text_chars: int


def _units(
    element: Tag,
    number: str,
    title: str,
    titles: Mapping[str, str],
    max_chars: int,
    *,
    recurse: bool = True,
) -> List[_Unit]:
    """Return the whole section if it fits, else its own content plus its split subsections."""
    children = [child for child in element.find_all("section", recursive=False)]
    whole_chars = _text_chars(element)
    if recurse and (whole_chars <= max_chars or not children):
        if whole_chars > max_chars:
            logger.warning("Section %s has %d chars and no subsections to split on.", number, whole_chars)
        return [_Unit(f"{number} {title}", _clean_html(element), whole_chars)]

    own = copy.copy(element)
    for child in own.find_all("section", recursive=False):
        child.decompose()
    scope = f"{number} {title} (own content only; its subsections are extracted separately)"
    units = [_Unit(scope, _clean_html(own), _text_chars(own))]
    if recurse:
        for child in children:
            child_number = (child.get("data-number") or "").strip()
            if not child_number:
                continue
            units.extend(_units(child, child_number, titles.get(child_number, child_number),
                                titles, max_chars))
    return units


def _pack(units: Sequence[_Unit], max_chars: int) -> List[ExtractionChunk]:
    """Combine consecutive small units into one call while they fit in ``max_chars``."""
    chunks: List[ExtractionChunk] = []
    current: List[_Unit] = []

    def flush() -> None:
        if current:
            chunks.append(ExtractionChunk(
                scope="; ".join(unit.scope for unit in current),
                html="\n".join(unit.html for unit in current),
                text_chars=sum(unit.text_chars for unit in current),
            ))
            current.clear()

    for unit in units:
        if current and sum(item.text_chars for item in current) + unit.text_chars > max_chars:
            flush()
        current.append(unit)
    flush()
    return chunks


def _clean_html(element: Tag) -> str:
    """Remove navigation links, scripts and presentation attributes to save input tokens."""
    fragment = copy.copy(element)
    for tag in fragment.find_all(_NOISE_TAGS):
        tag.decompose()
    for link in fragment.find_all("a", class_=_NOISE_LINK_CLASSES):
        link.decompose()
    for comment in fragment.find_all(string=lambda value: isinstance(value, Comment)):
        comment.extract()
    for tag in [fragment, *fragment.find_all(True)]:
        tag.attrs = {key: value for key, value in tag.attrs.items() if key in _KEEP_ATTRIBUTES}
    return _BLANK_LINES.sub("\n\n", str(fragment))


def _text_chars(element: Tag) -> int:
    return len(_normalize(element.get_text(" ")))


def _top_number(value: str) -> str:
    text = str(value).strip().rstrip(".")
    if not text.isdigit():
        raise ValueError(f"Section '{value}' must be a top-level ToC number such as 4.")
    return str(int(text))


def _record(
    value: Any, keys: Sequence[str], context: str, warnings: List[str]
) -> Optional[Dict[str, Any]]:
    if not isinstance(value, dict):
        _warn(warnings, f"{context} dropped: not an object.")
        return None
    record = {}
    for key in keys:
        item = value.get(key)
        if not isinstance(item, str) or not item.strip():
            _warn(warnings, f"{context} dropped: '{key}' must be a non-empty string.")
            return None
        record[key] = item.strip()
    return record


def _sparse(value: Any) -> Any:
    """Recursively remove null, empty-string, empty-list and empty-object values."""
    if isinstance(value, dict):
        cleaned = {key: _sparse(item) for key, item in value.items()}
        return {key: item for key, item in cleaned.items() if not _is_empty(item)}
    if isinstance(value, list):
        return [item for item in (_sparse(entry) for entry in value) if not _is_empty(item)]
    return value


def _is_empty(value: Any) -> bool:
    return value is None or (isinstance(value, (str, list, dict)) and not value)


def _fill(target: Dict[str, Any], source: Mapping[str, Any]) -> None:
    for key, value in source.items():
        target.setdefault(key, value)


def _warn(warnings: List[str], message: str) -> None:
    logger.warning(message)
    warnings.append(message)


def _normalize(value: str) -> str:
    return _WHITESPACE.sub(" ", value).strip()


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--all", action="store_true", help="Extract every top-level ToC section.")
    scope.add_argument("--sections", nargs="+", metavar="N",
                       help="Top-level ToC section numbers to extract, for example: 0 4 10.")
    parser.add_argument("--html", type=Path, default=DEFAULT_HTML_PATH, help="Framework HTML document.")
    parser.add_argument("--toc", type=Path, default=DEFAULT_TOC_PATH, help="Table of Contents text file.")
    parser.add_argument("--prompt", type=Path, default=DEFAULT_PROMPT_PATH, help="Extraction prompt file.")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR, help="Output directory.")
    parser.add_argument("--model", help="Gemini model (default: ARCHGUARD_MODEL).")
    parser.add_argument("--max-chunk-chars", type=int, default=DEFAULT_MAX_CHUNK_CHARS,
                        help=f"Text characters per Gemini call (default: {DEFAULT_MAX_CHUNK_CHARS}).")
    parser.add_argument("--max-attempts", type=int, default=DEFAULT_MAX_ATTEMPTS,
                        help=f"Attempts per Gemini call on overload, rate-limit or network errors "
                             f"(default: {DEFAULT_MAX_ATTEMPTS}).")
    parser.add_argument("--retry-delay", type=float, default=DEFAULT_RETRY_DELAY_SECONDS,
                        help=f"First retry delay in seconds; it doubles on each retry up to "
                             f"{MAX_RETRY_DELAY_SECONDS:.0f}s (default: {DEFAULT_RETRY_DELAY_SECONDS:.0f}).")
    parser.add_argument("--overwrite", action="store_true", help="Replace existing output files.")
    parser.add_argument("--no-resume", action="store_true",
                        help="Ignore the saved parts of unfinished sections and call Gemini for every part.")
    parser.add_argument("--dry-run", action="store_true",
                        help="Print the planned calls and output files without calling Gemini.")
    arguments = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    # Per-request HTTP and SDK messages hide the progress lines.
    for name in ("httpx", "google_genai"):
        logging.getLogger(name).setLevel(logging.WARNING)

    try:
        toc_text = arguments.toc.read_text(encoding="utf-8")
        toc = parse_toc(toc_text)
        prompt_template = load_prompt_template(arguments.prompt.read_text(encoding="utf-8"))
        plans = plan_extraction(
            arguments.html.read_text(encoding="utf-8"),
            toc,
            html_name=arguments.html.name,
            output_dir=arguments.output_dir,
            sections=None if arguments.all else arguments.sections,
            max_chunk_chars=arguments.max_chunk_chars,
        )
        retry_policy = gemini_client.RetryPolicy(
            max_attempts=arguments.max_attempts,
            base_delay_seconds=arguments.retry_delay,
            max_delay_seconds=max(MAX_RETRY_DELAY_SECONDS, arguments.retry_delay),
        )
        model = None if arguments.dry_run else arguments.model or get_llm_settings().model
    except (OSError, ValueError) as error:
        print(f"Could not prepare the extraction: {error}", file=sys.stderr)
        return 1

    failed: List[str] = []
    not_attempted: List[str] = []
    for position, plan in enumerate(plans):
        print(f"{plan.entry.number}. {plan.entry.title} -> {plan.output_path} "
              f"({len(plan.chunks)} call(s))")
        if arguments.dry_run:
            for chunk in plan.chunks:
                print(f"    - {chunk.text_chars:>7} chars: {chunk.scope}")
            continue
        if plan.output_path.exists() and not arguments.overwrite:
            print("    skipped: the file exists (use --overwrite to replace it)")
            continue
        try:
            graph = extract_section(
                plan,
                prompt_template=prompt_template,
                toc=toc,
                toc_text=toc_text,
                document_name=arguments.html.name,
                model=model,
                checkpoint_dir=checkpoint_dir_for(plan.output_path),
                reuse_checkpoints=not arguments.no_resume,
                retry_policy=retry_policy,
            )
        except gemini_client.GeminiUnavailableError as error:
            # The model is overloaded or unreachable, so later sections would fail too.
            print(f"    failed: {error}", file=sys.stderr)
            failed.append(plan.entry.number)
            not_attempted = [item.entry.number for item in plans[position + 1:]]
            break
        except ValueError as error:
            print(f"    failed: {error}", file=sys.stderr)
            failed.append(plan.entry.number)
            continue
        except KeyboardInterrupt:
            print("Interrupted.", file=sys.stderr)
            failed.append(plan.entry.number)
            not_attempted = [item.entry.number for item in plans[position + 1:]]
            break
        # Unexpected errors (for example a rejected request) only fail this section.
        except Exception as error:  # noqa: BLE001
            logger.exception("Section %s failed.", plan.entry.number)
            print(f"    failed: {error}", file=sys.stderr)
            failed.append(plan.entry.number)
            continue
        write_graph(plan.output_path, graph)
        remove_checkpoints(plan.output_path)
        print(f"    wrote {len(graph['nodes'])} nodes and {len(graph['relationships'])} relationships")

    if not failed:
        return 0
    print(f"Failed sections: {' '.join(failed)}.", file=sys.stderr)
    if not_attempted:
        print(f"Not attempted: {' '.join(not_attempted)}.", file=sys.stderr)
    saved_parts = sum(
        len(list(checkpoint_dir_for(plan.output_path).glob("part-*.json")))
        for plan in plans if plan.entry.number in failed
    )
    saved_note = (
        f"{saved_parts} completed part(s) are saved in {arguments.output_dir / _CHECKPOINT_ROOT} "
        "and are reused, so only the missing parts call Gemini. "
        if saved_parts else ""
    )
    print(f"{saved_note}To resume, run the command again with "
          f"--sections {' '.join(failed + not_attempted)}.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "DEFAULT_MAX_CHUNK_CHARS",
    "ExtractionChunk",
    "SCHEMA_VERSION",
    "SectionPlan",
    "TocEntry",
    "build_execution_input",
    "checkpoint_dir_for",
    "extract_section",
    "load_prompt_template",
    "main",
    "merge_graphs",
    "normalize_graph",
    "output_filename",
    "parse_toc",
    "plan_extraction",
    "remove_checkpoints",
    "write_graph",
]
