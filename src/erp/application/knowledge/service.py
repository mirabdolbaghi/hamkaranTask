"""Use cases for ingesting and querying the knowledge base."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from erp.application.identity.authorization import ensure_permission
from erp.domain.identity.models import Permission, User

from .dto import (
    EmbeddedKnowledgeDocument,
    IngestResult,
    KnowledgeSearchHit,
    KnowledgeStats,
    ParsedKnowledgeDocument,
    RagAnswer,
    TextEmbedder,
)
from .ports import KnowledgeRepository

DEFAULT_TOP_K = 3
MAX_TOP_K = 10
DEFAULT_MIN_SCORE = 0.08
NO_ANSWER_MESSAGE = "در اسناد دانش سازمانی مطلب مرتبطی یافت نشد."


def _embed_documents(embedder: TextEmbedder, texts: Sequence[str]) -> list[list[float]]:
    if not texts:
        return []
    method: Any = getattr(embedder, "embed_documents", None)
    if callable(method):
        vectors = method(texts)
    else:
        vectors = [embedder.embed(text) for text in texts]
    if len(vectors) != len(texts):
        raise RuntimeError(
            f"embedder returned {len(vectors)} vectors for {len(texts)} texts"
        )
    return vectors


def _embed_query(embedder: TextEmbedder, text: str) -> list[float]:
    method: Any = getattr(embedder, "embed_query", None)
    if callable(method):
        return method(text)
    return embedder.embed(text)


class IngestKnowledge:
    """Embeds parsed markdown documents and replaces the vector store contents."""

    def __init__(self, repository: KnowledgeRepository, embedder: TextEmbedder) -> None:
        self._repository = repository
        self._embedder = embedder
        
    def remove_exists_documents(self, documents: Sequence[ParsedKnowledgeDocument]) -> Sequence[ParsedKnowledgeDocument]:
        for i , doc in enumerate(documents,start=0):
            if self._repository.search_one(document_id = doc.document_id):
                del documents[i]
        return documents


    def execute(self, documents: Sequence[ParsedKnowledgeDocument]) -> IngestResult:
        # documents = self.remove_exists_documents(documents)
        if len(documents) == 0:
            return IngestResult(0)
        vectors = _embed_documents(self._embedder, [document.body for document in documents])
        embedded = [
            EmbeddedKnowledgeDocument(
                document_id=document.document_id,
                title=document.title,
                valid_from=document.valid_from,
                body=document.body,
                embedding=tuple(vector),
            )
            for document, vector in zip(documents, vectors, strict=True)
        ]
        return self._repository.add_documents(embedded)


class AskKnowledgeBase:
    """Answer a question by retrieving the closest policy documents with pgvector."""

    def __init__(
        self,
        repository: KnowledgeRepository,
        embedder: TextEmbedder,
        *,
        min_score: float = DEFAULT_MIN_SCORE,
    ) -> None:
        self._repository = repository
        self._embedder = embedder
        self._min_score = min_score

    def execute(
        self,
        user: User,
        question: str,
        *,
        top_k: int = DEFAULT_TOP_K,
    ) -> RagAnswer:
        ensure_permission(user, Permission.VIEW_REPORTS)
        cleaned = question.strip()
        if not cleaned:
            raise ValueError("question must not be empty")
        limit = max(1, min(top_k, MAX_TOP_K))

        embedding = _embed_query(self._embedder, cleaned)
        hits: list[KnowledgeSearchHit] = []
        if any(embedding):
            hits = [
                hit
                for hit in self._repository.search(embedding, limit)
                if hit.score >= self._min_score
            ]

        if not hits:
            return RagAnswer(question=cleaned, answer=NO_ANSWER_MESSAGE, sources=())

        answer = "بر اساس اسناد دانش سازمانی:\n\n" + "\n\n".join(
            f"[{hit.document_id}] {hit.body}" for hit in hits
        )
        return RagAnswer(question=cleaned, answer=answer, sources=tuple(hits))


class GetKnowledgeStatus:
    """Report how many documents are indexed in the vector store."""

    def __init__(
        self,
        repository: KnowledgeRepository,
        embedder: TextEmbedder,
    ) -> None:
        self._repository = repository
        self._embedder = embedder

    def execute(self, user: User) -> KnowledgeStats:
        ensure_permission(user, Permission.VIEW_REPORTS)
        return KnowledgeStats(
            documents_count=self._repository.stats(),
            embedding_dimensions=self._embedder.dimensions,
        )
