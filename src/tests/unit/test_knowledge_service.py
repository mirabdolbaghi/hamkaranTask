from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import pytest

from erp.application.knowledge.dto import (
    EmbeddedKnowledgeDocument,
    IngestResult,
    KnowledgeSearchHit,
    ParsedKnowledgeDocument,
)
from erp.application.knowledge.service import (
    NO_ANSWER_MESSAGE,
    AskKnowledgeBase,
    GetKnowledgeStatus,
    IngestKnowledge,
)
from erp.domain.identity.errors import PermissionDenied
from erp.domain.identity.models import Role
from tests.support import make_user

NOW_DATE = date(2026, 1, 1)


class FakeEmbedder:
    dimensions = 3

    def __init__(self, vector: list[float] | None = None) -> None:
        self.vector = vector if vector is not None else [1.0, 0.0, 0.0]
        self.calls: list[str] = []

    def embed(self, text: str) -> list[float]:
        self.calls.append(text)
        return list(self.vector)


@dataclass
class FakeKnowledgeRepository:
    hits: list[KnowledgeSearchHit] = field(default_factory=list)
    documents_count: int = 7
    replaced: list[EmbeddedKnowledgeDocument] = field(default_factory=list)
    search_calls: list[tuple[list[float] | tuple[float, ...], int]] = field(
        default_factory=list
    )

    def replace_documents(
        self, documents: list[EmbeddedKnowledgeDocument]
    ) -> IngestResult:
        self.replaced = list(documents)
        return IngestResult(documents_count=len(documents))

    def search(
        self, embedding: list[float] | tuple[float, ...], limit: int
    ) -> list[KnowledgeSearchHit]:
        self.search_calls.append((embedding, limit))
        return list(self.hits)[:limit]

    def stats(self) -> int:
        return self.documents_count


def _hit(document_id: str = "SAL-02", score: float = 0.8) -> KnowledgeSearchHit:
    return KnowledgeSearchHit(
        document_id=document_id,
        title="تخفیف خدمات",
        body="سقف تخفیف برای مشتری طلایی ۱۰ درصد است.",
        valid_from=NOW_DATE,
        score=score,
    )


def test_ingest_knowledge_embeds_documents_and_replaces_contents() -> None:
    repo = FakeKnowledgeRepository()
    embedder = FakeEmbedder()
    parsed = [
        ParsedKnowledgeDocument(
            document_id="SAL-02",
            title="تخفیف خدمات",
            valid_from=NOW_DATE,
            body="بخش اول. بخش دوم.",
        )
    ]

    result = IngestKnowledge(repo, embedder).execute(parsed)

    assert result == IngestResult(documents_count=1)
    assert embedder.calls == ["بخش اول. بخش دوم."]
    assert len(repo.replaced) == 1
    document = repo.replaced[0]
    assert document.document_id == "SAL-02"
    assert document.body == "بخش اول. بخش دوم."
    assert document.embedding == (1.0, 0.0, 0.0)


def test_ask_knowledge_base_answers_with_citations() -> None:
    repo = FakeKnowledgeRepository(hits=[_hit(score=0.8), _hit("FIN-02", 0.4)])
    embedder = FakeEmbedder()
    user = make_user(2, "user2", role=Role.ANALYST)

    answer = AskKnowledgeBase(repo, embedder, min_score=0.1).execute(
        user,
        "  سقف تخفیف مشتری طلایی چند درصد است؟  ",
        top_k=99,
    )

    assert answer.question == "سقف تخفیف مشتری طلایی چند درصد است؟"
    assert "بر اساس اسناد دانش سازمانی" in answer.answer
    assert "[SAL-02]" in answer.answer
    assert "[FIN-02]" in answer.answer
    assert [source.document_id for source in answer.sources] == ["SAL-02", "FIN-02"]
    assert embedder.calls == ["سقف تخفیف مشتری طلایی چند درصد است؟"]
    assert repo.search_calls[0][1] == 10


def test_ask_knowledge_base_filters_low_scores_and_handles_no_results() -> None:
    repo = FakeKnowledgeRepository(hits=[_hit(score=0.02)])
    user = make_user(1)

    answer = AskKnowledgeBase(repo, FakeEmbedder(), min_score=0.1).execute(
        user, "سؤال نامرتبط"
    )

    assert answer.answer == NO_ANSWER_MESSAGE
    assert answer.sources == ()

    zero_repo = FakeKnowledgeRepository()
    zero_answer = AskKnowledgeBase(
        zero_repo, FakeEmbedder([0.0, 0.0, 0.0])
    ).execute(user, "سؤال")
    assert zero_answer.sources == ()
    assert zero_repo.search_calls == []


def test_ask_knowledge_base_requires_permission_and_question() -> None:
    embedder = FakeEmbedder()
    service = AskKnowledgeBase(FakeKnowledgeRepository(), embedder)
    inactive = make_user(4, "disabled", is_active=False)

    with pytest.raises(PermissionDenied):
        service.execute(inactive, "سؤال")
    with pytest.raises(ValueError, match="must not be empty"):
        service.execute(make_user(1), "   ")
    assert embedder.calls == []


def test_get_knowledge_status_reports_repository_counts() -> None:
    status = GetKnowledgeStatus(FakeKnowledgeRepository(), FakeEmbedder()).execute(
        make_user(1)
    )

    assert status.documents_count == 7
    assert status.embedding_dimensions == 3
