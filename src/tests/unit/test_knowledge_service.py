from __future__ import annotations

from collections.abc import Sequence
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
    existing_ids: set[str] = field(default_factory=set)
    added: list[EmbeddedKnowledgeDocument] = field(default_factory=list)
    existing_id_queries: list[list[str]] = field(default_factory=list)
    search_calls: list[tuple[list[float] | tuple[float, ...], int]] = field(
        default_factory=list
    )

    def existing_document_ids(self, document_ids: Sequence[str]) -> set[str]:
        self.existing_id_queries.append(list(document_ids))
        return set(document_ids) & self.existing_ids

    def add_documents(
        self, documents: list[EmbeddedKnowledgeDocument]
    ) -> IngestResult:
        self.added.extend(documents)
        self.existing_ids.update(document.document_id for document in documents)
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


def test_ingest_knowledge_embeds_new_documents() -> None:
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
    assert repo.existing_id_queries == [["SAL-02"]]
    assert embedder.calls == ["بخش اول. بخش دوم."]
    assert len(repo.added) == 1
    document = repo.added[0]
    assert document.document_id == "SAL-02"
    assert document.body == "بخش اول. بخش دوم."
    assert document.embedding == (1.0, 0.0, 0.0)


def test_ingest_knowledge_skips_documents_already_in_database() -> None:
    repo = FakeKnowledgeRepository(existing_ids={"SAL-02"})
    embedder = FakeEmbedder()
    parsed = [
        ParsedKnowledgeDocument(
            document_id="SAL-02",
            title="تخفیف خدمات",
            valid_from=NOW_DATE,
            body="محتوای قبلی",
        ),
        ParsedKnowledgeDocument(
            document_id="FIN-01",
            title="گزارش فروش خالص",
            valid_from=NOW_DATE,
            body="محتوای جدید",
        ),
    ]

    result = IngestKnowledge(repo, embedder).execute(parsed)

    assert result == IngestResult(documents_count=1)
    assert embedder.calls == ["محتوای جدید"]
    assert [document.document_id for document in repo.added] == ["FIN-01"]


def test_ingest_knowledge_does_not_embed_when_all_documents_exist() -> None:
    repo = FakeKnowledgeRepository(existing_ids={"SAL-02", "FIN-01"})
    embedder = FakeEmbedder()
    parsed = [
        ParsedKnowledgeDocument(
            document_id="SAL-02",
            title="تخفیف خدمات",
            valid_from=NOW_DATE,
            body="محتوای قبلی",
        ),
        ParsedKnowledgeDocument(
            document_id="FIN-01",
            title="گزارش فروش خالص",
            valid_from=NOW_DATE,
            body="محتوای دیگر",
        ),
    ]

    result = IngestKnowledge(repo, embedder).execute(parsed)

    assert result == IngestResult(documents_count=0)
    assert embedder.calls == []
    assert repo.added == []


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
