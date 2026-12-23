from __future__ import annotations

from datetime import date
from pathlib import Path

import psycopg

from erp.application.knowledge.service import (
    NO_ANSWER_MESSAGE,
    AskKnowledgeBase,
)
from erp.domain.identity.models import Role
from erp.infrastructure.db.knowledge import PostgresKnowledgeRepository
from erp.infrastructure.knowledge.ingest import ingest_knowledge
from tests.support import TEHRAN, TestHashEmbedder, make_user

KNOWLEDGE_DIR = Path(__file__).resolve().parents[3] / "knowledge"


def test_ingest_knowledge_into_pgvector_and_search(
    db_conn: psycopg.Connection,
) -> None:
    first = ingest_knowledge(db_conn, KNOWLEDGE_DIR, embedder=TestHashEmbedder())
    second = ingest_knowledge(db_conn, KNOWLEDGE_DIR, embedder=TestHashEmbedder())

    assert first.documents_count == 7
    assert second.documents_count == 0

    columns = {
        (row["table_name"], row["column_name"])
        for row in db_conn.execute(
            """
            SELECT table_name, column_name
            FROM information_schema.columns
            WHERE table_schema = 'knowledge'
            """
        ).fetchall()
    }
    assert columns == {
        ("documents", "document_id"),
        ("documents", "title"),
        ("documents", "valid_from"),
        ("documents", "body"),
        ("documents", "embedding"),
        ("documents", "updated_at"),
    }
    chunks_table = db_conn.execute(
        "SELECT to_regclass('knowledge.chunks') AS table_name"
    ).fetchone()["table_name"]
    assert chunks_table is None

    rows = db_conn.execute(
        """
        SELECT document_id, vector_dims(embedding) AS dims
        FROM knowledge.documents
        """
    ).fetchall()
    assert {row["document_id"] for row in rows} == {
        "CRM-01",
        "FIN-01",
        "FIN-02",
        "OPS-01",
        "OPS-02",
        "SAL-01",
        "SAL-02",
    }
    assert all(row["dims"] == 1536  for row in rows)

    embedder = TestHashEmbedder()
    repository = PostgresKnowledgeRepository(db_conn)

    discount_hits = repository.search(
        embedder.embed("سقف تخفیف برای مشتری طلایی چند درصد است؟"), 3
    )
    assert discount_hits[0].document_id == "SAL-02"
    assert 0.0 < discount_hits[0].score <= 1.0
    assert str(discount_hits[0].valid_from) == "2026-01-01"
    assert "۱۰ درصد" in discount_hits[0].body

    overdue_hits = repository.search(
        embedder.embed("مانده معوق فاکتور قطعی و تاریخ سررسید"), 3
    )
    assert overdue_hits[0].document_id == "FIN-02"


def test_ingest_knowledge_is_idempotent_on_counts(
    db_conn: psycopg.Connection,
) -> None:
    first = ingest_knowledge(db_conn, KNOWLEDGE_DIR, embedder=TestHashEmbedder())
    second = ingest_knowledge(db_conn, KNOWLEDGE_DIR, embedder=TestHashEmbedder())

    assert first.documents_count == 7
    assert second.documents_count == 0
    documents = PostgresKnowledgeRepository(db_conn).stats()
    assert documents == 7


def test_ingest_knowledge_adds_only_missing_documents(
    db_conn: psycopg.Connection,
) -> None:
    ingest_knowledge(db_conn, KNOWLEDGE_DIR, embedder=TestHashEmbedder())
    db_conn.execute(
        "DELETE FROM knowledge.documents WHERE document_id = 'SAL-02'"
    )

    result = ingest_knowledge(
        db_conn, KNOWLEDGE_DIR, embedder=TestHashEmbedder()
    )

    assert result.documents_count == 1
    assert PostgresKnowledgeRepository(db_conn).stats() == 7


def test_ask_knowledge_base_use_case_returns_sources(
    db_conn: psycopg.Connection,
) -> None:
    ingest_knowledge(db_conn, KNOWLEDGE_DIR, embedder=TestHashEmbedder())
    use_case = AskKnowledgeBase(
        PostgresKnowledgeRepository(db_conn), TestHashEmbedder()
    )
    user = make_user(1, "user1", role=Role.SALES_EXPERT, branch=TEHRAN)

    result = use_case.execute(
        user, "سقف تخفیف مشتری طلایی چند درصد است؟", top_k=3
    )

    assert "بر اساس اسناد دانش سازمانی" in result.answer
    assert "[SAL-02]" in result.answer
    assert result.sources
    assert result.sources[0].document_id == "SAL-02"
    assert result.sources[0].valid_from == date(2026, 1, 1)

    no_match = use_case.execute(
        user, "دستور پخت قورمه سبزی با گوشت گوسفند"
    )
    assert no_match.answer == NO_ANSWER_MESSAGE
    assert list(no_match.sources) == []
