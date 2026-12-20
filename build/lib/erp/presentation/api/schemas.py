from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field

from erp.application.knowledge.dto import KnowledgeSearchHit, KnowledgeStats, RagAnswer
from erp.application.reporting.dto import BranchOverview
from erp.domain.identity.models import User


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=200)


class UserResponse(BaseModel):
    id: int
    username: str
    display_name: str
    role: str
    role_label: str
    branch: str
    permissions: list[str]

    @classmethod
    def from_domain(cls, user: User) -> UserResponse:
        return cls(
            id=user.id,
            username=user.username,
            display_name=user.display_name,
            role=user.role.value,
            role_label=user.role.label,
            branch=user.branch,
            permissions=sorted(permission.value for permission in user.permissions),
        )


class BranchOverviewResponse(BaseModel):
    branch: str
    customers_count: int
    posted_invoices_count: int
    active_services_count: int
    net_sales_rial: int

    @classmethod
    def from_dto(cls, overview: BranchOverview) -> BranchOverviewResponse:
        return cls(
            branch=overview.branch,
            customers_count=overview.customers_count,
            posted_invoices_count=overview.posted_invoices_count,
            active_services_count=overview.active_services_count,
            net_sales_rial=overview.net_sales_rial,
        )


class KnowledgeAskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=3, ge=1, le=10)


class KnowledgeSourceResponse(BaseModel):
    document_id: str
    title: str
    body: str
    valid_from: date | None
    score: float

    @classmethod
    def from_hit(cls, hit: KnowledgeSearchHit) -> KnowledgeSourceResponse:
        return cls(
            document_id=hit.document_id,
            title=hit.title,
            body=hit.body,
            valid_from=hit.valid_from,
            score=round(hit.score, 6),
        )


class KnowledgeAskResponse(BaseModel):
    question: str
    answer: str
    sources: list[KnowledgeSourceResponse]

    @classmethod
    def from_dto(cls, result: RagAnswer) -> KnowledgeAskResponse:
        return cls(
            question=result.question,
            answer=result.answer,
            sources=[
                KnowledgeSourceResponse.from_hit(hit) for hit in result.sources
            ],
        )


class KnowledgeStatusResponse(BaseModel):
    documents_count: int
    embedding_dimensions: int

    @classmethod
    def from_dto(cls, stats: KnowledgeStats) -> KnowledgeStatusResponse:
        return cls(
            documents_count=stats.documents_count,
            embedding_dimensions=stats.embedding_dimensions,
        )
