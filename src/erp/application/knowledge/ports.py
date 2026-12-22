"""Knowledge-base ports."""

from __future__ import annotations

from typing import Protocol
from datetime import date
from .dto import (
    EmbeddedKnowledgeDocument,
    IngestResult,
    KnowledgeSearchHit,
)


class KnowledgeRepository(Protocol):
    """Interface implemented by vector-store adapters."""

    def add_documents(
        self, documents: list[EmbeddedKnowledgeDocument]
    ) -> IngestResult: ...

    def search(
        self, embedding: list[float] | tuple[float, ...], limit: int
    ) -> list[KnowledgeSearchHit]: ...

    def search_one(self,document_id:str = None,valid_from: date = None
    ) -> list[KnowledgeSearchHit]: ...

    def stats(self) -> int: ...
