from __future__ import annotations

from pathlib import Path

import psycopg
from fastapi.testclient import TestClient

from erp.application.knowledge.service import NO_ANSWER_MESSAGE
from erp.infrastructure.db.knowledge import PostgresKnowledgeRepository
from erp.infrastructure.knowledge.ingest import ingest_knowledge
from tests.support import MSG_INVALID_SESSION, TestHashEmbedder

KNOWLEDGE_DIR = Path(__file__).resolve().parents[3] / "knowledge"


def test_ingest_knowledge_into_pgvector_and_search(
    db_conn: psycopg.Connection,
) -> None:
    first = ingest_knowledge(db_conn, KNOWLEDGE_DIR, embedder=TestHashEmbedder())
    second = ingest_knowledge(db_conn, KNOWLEDGE_DIR, embedder=TestHashEmbedder())

    assert first.documents_count == 7
    assert second == first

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
    assert all(row["dims"] == 768 for row in rows)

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
    ingest_knowledge(db_conn, KNOWLEDGE_DIR, embedder=TestHashEmbedder())
    ingest_knowledge(db_conn, KNOWLEDGE_DIR, embedder=TestHashEmbedder())

    documents = PostgresKnowledgeRepository(db_conn).stats()
    assert documents == 7


def test_ask_knowledge_api_end_to_end(
    api_client: TestClient,
    db_conn: psycopg.Connection,
) -> None:
    ingest_knowledge(db_conn, KNOWLEDGE_DIR, embedder=TestHashEmbedder())

    anonymous = api_client.post(
        "/api/assistant/ask",
        json={"question": "سقف تخفیف مشتری طلایی چند درصد است؟"},
    )
    assert anonymous.status_code == 401
    assert anonymous.json() == {"detail": MSG_INVALID_SESSION}

    login = api_client.post(
        "/api/auth/login", json={"username": "user1", "password": "demo1-erp"}
    )
    assert login.status_code == 200

    response = api_client.post(
        "/api/assistant/ask",
        json={"question": "سقف تخفیف مشتری طلایی چند درصد است؟", "top_k": 3},
    )
    assert response.status_code == 200
    body = response.json()
    assert "بر اساس اسناد دانش سازمانی" in body["answer"]
    assert "[SAL-02]" in body["answer"]
    assert body["sources"]
    assert set(body["sources"][0]) == {
        "document_id",
        "title",
        "body",
        "valid_from",
        "score",
    }
    assert body["sources"][0]["document_id"] == "SAL-02"
    assert body["sources"][0]["valid_from"] == "2026-01-01"

    no_match = api_client.post(
        "/api/assistant/ask",
        json={"question": "دستور پخت قورمه سبزی با گوشت گوسفند"},
    )
    assert no_match.status_code == 200
    assert no_match.json()["answer"] == NO_ANSWER_MESSAGE
    assert no_match.json()["sources"] == []

    status = api_client.get("/api/knowledge/status")
    assert status.status_code == 200
    assert status.json() == {
        "documents_count": 7,
        "embedding_dimensions": 768,
    }
