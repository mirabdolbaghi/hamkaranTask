"""PostgreSQL + pgvector adapter for the knowledge repository."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
import psycopg
from psycopg.rows import dict_row

from erp.application.knowledge.dto import (
    EmbeddedKnowledgeDocument,
    IngestResult,
    KnowledgeSearchHit,
)

_ADVISORY_LOCK_KEY = 0x45525002


def vector_to_text(values: Sequence[float]) -> str:
    return "[" + ",".join(f"{float(value):.9g}" for value in values) + "]"


class PostgresKnowledgeRepository:
    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    def add_documents(
        self, documents: list[EmbeddedKnowledgeDocument]
    ) -> IngestResult:
        with self._conn.transaction():
            with self._conn.cursor() as cur:
                cur.execute("SELECT pg_advisory_xact_lock(%s)", (_ADVISORY_LOCK_KEY,))
                cur.execute("DELETE FROM knowledge.documents")
                for document in documents:
                    cur.execute(
                        """
                        INSERT INTO knowledge.documents (
                            document_id, title, valid_from, body, embedding
                        )
                        VALUES (%s, %s, %s, %s, %s::vector)
                        """,
                        (
                            document.document_id,
                            document.title,
                            document.valid_from,
                            document.body,
                            vector_to_text(document.embedding),
                        ),
                    )
        return IngestResult(documents_count=len(documents))

    def search(
        self,
        embedding: list[float] | tuple[float, ...],
        limit: int,
    ) -> list[KnowledgeSearchHit]:
        query_vector = vector_to_text(embedding)
        with self._conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT
                    document_id,
                    title,
                    valid_from,
                    body,
                    (1 - (embedding <=> %(embedding)s::vector))::float8 AS score
                FROM knowledge.documents
                ORDER BY embedding <=> %(embedding)s::vector, document_id
                LIMIT %(limit)s
                """,
                {"embedding": query_vector, "limit": limit},
            )
            rows = cur.fetchall()
        return [
            KnowledgeSearchHit(
                document_id=row["document_id"],
                title=row["title"],
                body=row["body"],
                valid_from=row["valid_from"],
                score=float(row["score"]),
            )
            for row in rows
        ]

    def search_one(self,document_id:str = None,valid_from: date = None):
        with self._conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT * FROM knowledge.documents
                WHERE (%(document_id)s::text IS NULL OR document_id = %(document_id)s::text)
                AND (%(valid_from)s::date IS NULL OR valid_from = %(valid_from)s::date)
                """,
                {"document_id": document_id, "valid_from": valid_from},
            )
            row = cur.fetchone()
            if not row:
                return None
            return EmbeddedKnowledgeDocument(
                    document_id=row["document_id"],
                    title=row["title"],
                    body=row["body"],
                    valid_from=row["valid_from"],
                    embedding=row["embedding"],
                )
                
            
    
    def stats(self) -> int:
        with self._conn.cursor(row_factory=dict_row) as cur:
            cur.execute("SELECT count(*)::int AS documents_count FROM knowledge.documents")
            row = cur.fetchone()
        assert row is not None
        return row["documents_count"]
