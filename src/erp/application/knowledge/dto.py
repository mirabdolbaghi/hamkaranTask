"""Knowledge-base retrieval and answer use cases."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Protocol


@dataclass(frozen=True, slots=True)
class KnowledgeDocument:
    """Content fields shared by every stored or retrieved knowledge document."""

    document_id: str
    title: str
    valid_from: date | None
    body: str


@dataclass(frozen=True, slots=True)
class ParsedKnowledgeDocument(KnowledgeDocument):
    """A markdown document read from the knowledge directory."""


@dataclass(frozen=True, slots=True)
class EmbeddedKnowledgeDocument(KnowledgeDocument):
    embedding: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class KnowledgeSearchHit(KnowledgeDocument):
    score: float


@dataclass(frozen=True, slots=True)
class RagAnswer:
    question: str
    answer: str
    sources: tuple[KnowledgeSearchHit, ...]


@dataclass(frozen=True, slots=True)
class IngestResult:
    documents_count: int


@dataclass(frozen=True, slots=True)
class KnowledgeStats:
    documents_count: int
    embedding_dimensions: int


class TextEmbedder(Protocol):
    """Converts text into a fixed-size dense embedding vector."""

    @property
    def dimensions(self) -> int: ...

    def embed(self, text: str) -> list[float]: ...

    def embed_query(self, text: str) -> list[float]: ...

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...

