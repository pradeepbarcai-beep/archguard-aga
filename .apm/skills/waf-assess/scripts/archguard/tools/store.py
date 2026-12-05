"""In-memory stores for ingested documents and assessment reports.

Tools pass small handles (``document_id``) instead of large HTML blobs, and
reports are cached so follow-up questions do not trigger new scoring calls.
Both stores are bounded (least recently used items are evicted) and
thread-safe. They can be swapped for a persistent store later without
changing the tool signatures.
"""

from collections import OrderedDict
from threading import Lock
from typing import Generic, Hashable, List, Optional, Tuple, TypeVar

from ..ingestion.html_document import ParsedDocument
from ..scoring.models import AssessmentReport


KeyT = TypeVar("KeyT", bound=Hashable)
ValueT = TypeVar("ValueT")

# Cache key for reports: (document_id, profile_hash, graph_version, group_ids).
ReportKey = Tuple[str, str, str, Tuple[str, ...]]


class _LruStore(Generic[KeyT, ValueT]):
    def __init__(self, max_items: int) -> None:
        self._items: "OrderedDict[KeyT, ValueT]" = OrderedDict()
        self._max_items = max_items
        self._lock = Lock()

    def put(self, key: KeyT, value: ValueT) -> None:
        with self._lock:
            self._items[key] = value
            self._items.move_to_end(key)
            while len(self._items) > self._max_items:
                self._items.popitem(last=False)

    def get(self, key: KeyT) -> Optional[ValueT]:
        with self._lock:
            value = self._items.get(key)
            if value is not None:
                self._items.move_to_end(key)
            return value

    def items(self) -> List[Tuple[KeyT, ValueT]]:
        with self._lock:
            return list(self._items.items())

    def clear(self) -> None:
        with self._lock:
            self._items.clear()

    def __len__(self) -> int:
        return len(self._items)


class DocumentStore(_LruStore[str, ParsedDocument]):
    """Parsed documents keyed by their content-derived ``document_id``."""

    def __init__(self, max_items: int = 50) -> None:
        super().__init__(max_items)

    def add(self, document: ParsedDocument) -> None:
        self.put(document.document_id, document)

    def require(self, document_id: str) -> ParsedDocument:
        document = self.get(document_id)
        if document is None:
            raise ValueError(
                f"Unknown document_id '{document_id}'. Ingest the document first with ingest_document."
            )
        return document


class ReportStore(_LruStore[ReportKey, AssessmentReport]):
    """Assessment reports keyed by document, profile, graph version, and groups."""

    def __init__(self, max_items: int = 200) -> None:
        super().__init__(max_items)

    def find_with_group(
        self, document_id: str, profile_hash: str, graph_version: Optional[str], group_id: str
    ) -> Optional[AssessmentReport]:
        """Return the most recent cached report for the document that includes ``group_id``."""
        for (doc_id, p_hash, version, groups), report in reversed(self.items()):
            if (
                doc_id == document_id
                and p_hash == profile_hash
                and (graph_version is None or version == graph_version)
                and group_id in groups
            ):
                return report
        return None


__all__ = ["DocumentStore", "ReportKey", "ReportStore"]
