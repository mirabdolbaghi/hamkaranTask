from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field, model_validator

from erp.application.invoicing.dto import CreatedInvoice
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


class InvoiceCreateRequest(BaseModel):
    customer_id: int | None = Field(default=None, gt=0)
    customer_name: str | None = Field(default=None, min_length=1, max_length=200)
    service_id: int | None = Field(default=None, gt=0)
    service_name: str | None = Field(default=None, min_length=1, max_length=200)
    quantity: int = Field(gt=0)
    discount_pct: int = Field(default=0, ge=0, le=100)
    due_date: date | None = None

    @model_validator(mode="after")
    def require_customer_and_service(self) -> InvoiceCreateRequest:
        has_customer_name = bool(self.customer_name and self.customer_name.strip())
        has_service_name = bool(self.service_name and self.service_name.strip())
        if self.customer_id is None and not has_customer_name:
            raise ValueError("customer_id or customer_name is required")
        if self.service_id is None and not has_service_name:
            raise ValueError("service_id or service_name is required")
        return self


class InvoiceResponse(BaseModel):
    id: int
    customer_id: int
    customer_name: str
    service_id: int
    service_name: str
    quantity: int
    unit_rial: int
    discount_pct: int
    total_rial: int
    status: str
    issued: date
    due: date

    @classmethod
    def from_dto(cls, invoice: CreatedInvoice) -> InvoiceResponse:
        return cls(
            id=invoice.id,
            customer_id=invoice.customer_id,
            customer_name=invoice.customer_name,
            service_id=invoice.service_id,
            service_name=invoice.service_name,
            quantity=invoice.quantity,
            unit_rial=invoice.unit_rial,
            discount_pct=invoice.discount_pct,
            total_rial=invoice.total_rial,
            status=invoice.status,
            issued=invoice.issued,
            due=invoice.due,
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
