"""Knowledge-base ports."""

from __future__ import annotations

from typing import Protocol

from .dto import (
    EmbeddedKnowledgeDocument,
    IngestResult,
    KnowledgeSearchHit,
)


class KnowledgeRepository(Protocol):
    """Interface implemented by vector-store adapters."""

    def replace_documents(
        self, documents: list[EmbeddedKnowledgeDocument]
    ) -> IngestResult: ...

    def search(
        self, embedding: list[float] | tuple[float, ...], limit: int
    ) -> list[KnowledgeSearchHit]: ...

    def stats(self) -> int: ...
