from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from fastapi.testclient import TestClient

from erp.application.knowledge.dto import (
    EmbeddedKnowledgeDocument,
    IngestResult,
    KnowledgeSearchHit,
)
from erp.application.knowledge.service import AskKnowledgeBase, GetKnowledgeStatus
from erp.presentation.api.dependencies import (
    get_ask_knowledge_use_case,
    get_knowledge_status_use_case,
)
from tests.support import MSG_INVALID_SESSION, PASSWORD


class StaticEmbedder:
    dimensions = 4

    def embed(self, text: str) -> list[float]:
        return [1.0, 0.0, 0.0, 0.0]


@dataclass
class StubKnowledgeRepository:
    hits: list[KnowledgeSearchHit]

    def replace_documents(
        self, documents: list[EmbeddedKnowledgeDocument]
    ) -> IngestResult:
        return IngestResult(len(documents))

    def search(self, embedding, limit: int) -> list[KnowledgeSearchHit]:
        return self.hits[:limit]

    def stats(self) -> int:
        return 7


def _configure(api_app, hits: list[KnowledgeSearchHit]) -> None:
    repo = StubKnowledgeRepository(hits)
    api_app.dependency_overrides[get_ask_knowledge_use_case] = lambda: AskKnowledgeBase(
        repo, StaticEmbedder(), min_score=0.1
    )
    api_app.dependency_overrides[get_knowledge_status_use_case] = (
        lambda: GetKnowledgeStatus(repo, StaticEmbedder())
    )


def _hit() -> KnowledgeSearchHit:
    return KnowledgeSearchHit(
        document_id="SAL-02",
        title="تخفیف خدمات",
        body="سقف تخفیف برای مشتری طلایی ۱۰ درصد است.",
        valid_from=date(2026, 1, 1),
        score=0.73,
    )


def test_knowledge_endpoints_require_authentication(api_app, api_client: TestClient) -> None:
    _configure(api_app, [_hit()])

    ask = api_client.post("/api/assistant/ask", json={"question": "سؤال"})
    status = api_client.get("/api/knowledge/status")

    assert ask.status_code == 401
    assert ask.json() == {"detail": MSG_INVALID_SESSION}
    assert status.status_code == 401
    assert status.json() == {"detail": MSG_INVALID_SESSION}


def test_ask_endpoint_returns_answer_with_sources(api_app, api_client: TestClient) -> None:
    _configure(api_app, [_hit()])
    login = api_client.post(
        "/api/auth/login", json={"username": "user1", "password": PASSWORD}
    )
    assert login.status_code == 200

    response = api_client.post(
        "/api/assistant/ask",
        json={"question": "سقف تخفیف مشتری طلایی چند درصد است؟", "top_k": 3},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["question"] == "سقف تخفیف مشتری طلایی چند درصد است؟"
    assert "بر اساس اسناد دانش سازمانی" in body["answer"]
    assert "[SAL-02]" in body["answer"]
    assert body["sources"] == [
        {
            "document_id": "SAL-02",
            "title": "تخفیف خدمات",
            "body": "سقف تخفیف برای مشتری طلایی ۱۰ درصد است.",
            "valid_from": "2026-01-01",
            "score": 0.73,
        }
    ]


def test_ask_endpoint_validates_question(api_app, api_client: TestClient) -> None:
    _configure(api_app, [])
    api_client.post(
        "/api/auth/login", json={"username": "user2", "password": PASSWORD}
    )

    empty = api_client.post("/api/assistant/ask", json={"question": ""})
    too_large = api_client.post(
        "/api/assistant/ask", json={"question": "سؤال", "top_k": 50}
    )

    assert empty.status_code == 422
    assert too_large.status_code == 422


def test_knowledge_status_endpoint(api_app, api_client: TestClient) -> None:
    _configure(api_app, [])
    api_client.post(
        "/api/auth/login", json={"username": "user2", "password": PASSWORD}
    )

    response = api_client.get("/api/knowledge/status")

    assert response.status_code == 200
    assert response.json() == {
        "documents_count": 7,
        "embedding_dimensions": 4,
    }
