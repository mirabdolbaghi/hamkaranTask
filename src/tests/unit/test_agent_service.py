from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta

import pytest

from erp.application.agent.dto import (
    AgentHistoryMessage,
    AssistantTurn,
    ChatMessage,
    ToolCall,
    ToolDefinition,
)
from erp.application.agent.service import RunAssistantAgent
from erp.application.agent.tools import AssistantToolkit
from erp.application.invoicing.dto import (
    CreatedInvoice,
    InvoiceDetails,
    InvoiceLine,
    InvoiceSummary,
)
from erp.application.knowledge.dto import (
    EmbeddedKnowledgeDocument,
    IngestResult,
    KnowledgeSearchHit,
)
from erp.application.knowledge.service import AskKnowledgeBase
from erp.application.reporting.dto import (
    BranchOverview,
    CustomerPurchaseHistoryLine,
    MonthlyNetSalesComparison,
    OverdueCustomerBalance,
    OverdueSummary,
    TopServiceSales,
)
from erp.domain.identity.errors import PermissionDenied
from erp.domain.identity.models import Role
from erp.domain.invoicing.errors import (
    CustomerHasInvoices,
    CustomerNotFound,
    InvoiceNotFound,
    ServiceNotFound,
)
from erp.domain.invoicing.models import Customer, Service, calculate_net_amount_rial
from tests.support import TEHRAN, make_user

TODAY = date(2026, 12, 31)


class StaticEmbedder:
    dimensions = 3

    def embed(self, text: str) -> list[float]:
        return [1.0, 0.0, 0.0]

    def embed_query(self, text: str) -> list[float]:
        return [1.0, 0.0, 0.0]

    def embed_documents(self, texts):
        return [[1.0, 0.0, 0.0] for _ in texts]


@dataclass
class FakeKnowledgeRepository:
    hits: list[KnowledgeSearchHit] = field(default_factory=list)
    existing_ids: set[str] = field(default_factory=set)
    added: list[EmbeddedKnowledgeDocument] = field(default_factory=list)

    def existing_document_ids(self, document_ids: Sequence[str]) -> set[str]:
        return set(document_ids) & self.existing_ids

    def add_documents(
        self, documents: list[EmbeddedKnowledgeDocument]
    ) -> IngestResult:
        self.added.extend(documents)
        self.existing_ids.update(document.document_id for document in documents)
        return IngestResult(len(documents))

    def search(self, embedding, limit: int) -> list[KnowledgeSearchHit]:
        return self.hits[:limit]

    def stats(self) -> int:
        return len(self.hits)


@dataclass
class FakeReportingRepository:
    branch_requests: list[str] = field(default_factory=list)

    def _branch(self, branch: str | None) -> str:
        assert branch is not None
        self.branch_requests.append(branch)
        return branch

    def get_overview(self, branch: str) -> BranchOverview:
        self._branch(branch)
        return BranchOverview(
            branch=branch,
            customers_count=75,
            posted_invoices_count=1388,
            active_services_count=7,
            net_sales_rial=581_875_924_000,
        )

    def direct_net_sales(
        self,
        start_date: date,
        end_date: date,
        branch: str | None = None,
        service_id: int | None = None,
    ) -> int:
        self._branch(branch)
        return 99_160_900_000

    def get_overdue_customers(
        self, reference_date: date, branch: str | None = None
    ) -> list[OverdueCustomerBalance]:
        self._branch(branch)
        return [
            OverdueCustomerBalance(
                customer_id=1,
                customer_name="Aria",
                branch=branch or "",
                overdue_balance_rial=500,
            )
        ]

    def get_overdue_summary(
        self, reference_date: date, branch: str | None = None
    ) -> OverdueSummary:
        return OverdueSummary(
            customers_with_overdue_debt_count=1,
            outstanding_overdue_balance_rial=500,
        )

    def get_top_services(
        self,
        start_date: date,
        end_date: date,
        branch: str | None = None,
        limit: int = 3,
    ) -> list[TopServiceSales]:
        self._branch(branch)
        return [TopServiceSales(service_id=5, service_name="Support", net_sales_rial=100)]

    def compare_monthly_net_sales(
        self, first_month: date, second_month: date, branch: str | None = None
    ) -> MonthlyNetSalesComparison:
        self._branch(branch)
        return MonthlyNetSalesComparison(
            first_month=first_month.replace(day=1),
            second_month=second_month.replace(day=1),
            first_month_net_sales_rial=100,
            second_month_net_sales_rial=120,
            change_rial=20,
            change_pct=20.0,
            percentage_explanation=None,
        )

    def get_customer_purchase_history(
        self,
        customer_name: str,
        start_date: date,
        end_date: date,
        branch: str | None = None,
    ) -> list[CustomerPurchaseHistoryLine]:
        self._branch(branch)
        return [
            CustomerPurchaseHistoryLine(
                invoice_date=date(2026, 12, 21),
                service_id=5,
                service_name="Support",
                net_amount_rial=769_500_000,
            )
        ]

    def get_active_customers_count(
        self, reference_date: date, branch: str | None = None
    ) -> int:
        self._branch(branch)
        return 42


@dataclass
class FakeInvoicingRepository:
    customers: dict[int, Customer] = field(default_factory=dict)
    services: dict[int, Service] = field(default_factory=dict)
    invoices: dict[int, InvoiceDetails] = field(default_factory=dict)
    _next_invoice_id: int = 7001
    _next_customer_id: int = 301

    def get_customer(self, customer_id: int) -> Customer | None:
        return self.customers.get(customer_id)

    def get_customer_by_name(self, customer_name: str) -> Customer | None:
        return next(
            (c for c in self.customers.values() if c.name == customer_name), None
        )

    def list_customers(
        self, branch: str, search: str | None = None
    ) -> list[Customer]:
        values = [c for c in self.customers.values() if c.branch == branch]
        if search:
            values = [c for c in values if search in c.name]
        return sorted(values, key=lambda c: c.id)

    def create_customer(
        self, *, name: str, branch: str, tier: str
    ) -> Customer:
        customer = Customer(
            id=self._next_customer_id, name=name, branch=branch, tier=tier
        )
        self._next_customer_id += 1
        self.customers[customer.id] = customer
        return customer

    def update_customer(
        self,
        *,
        customer_id: int,
        branch: str,
        name: str | None,
        tier: str | None,
    ) -> Customer | None:
        existing = self.customers.get(customer_id)
        if existing is None or existing.branch != branch:
            return None
        updated = Customer(
            id=existing.id,
            name=name if name is not None else existing.name,
            branch=existing.branch,
            tier=tier if tier is not None else existing.tier,
        )
        self.customers[customer_id] = updated
        return updated

    def delete_customer(self, customer_id: int, branch: str) -> bool:
        existing = self.customers.get(customer_id)
        if existing is None or existing.branch != branch:
            return False
        if any(i.customer_id == customer_id for i in self.invoices.values()):
            raise CustomerHasInvoices(customer_id)
        del self.customers[customer_id]
        return True

    def get_service(self, service_id: int) -> Service | None:
        return self.services.get(service_id)

    def get_service_by_name(self, service_name: str) -> Service | None:
        return next(
            (s for s in self.services.values() if s.name == service_name), None
        )

    def create_invoice(
        self,
        *,
        customer: Customer,
        service: Service,
        quantity: int,
        discount_pct: int,
        issued: date,
        due: date,
        total_rial: int,
    ) -> CreatedInvoice:
        invoice_id = self._next_invoice_id
        self._next_invoice_id += 1
        self.invoices[invoice_id] = InvoiceDetails(
            id=invoice_id,
            customer_id=customer.id,
            customer_name=customer.name,
            status="posted",
            issued=issued,
            due=due,
            total_rial=total_rial,
            lines=(
                InvoiceLine(
                    service_id=service.id,
                    service_name=service.name,
                    quantity=quantity,
                    unit_rial=service.price_rial,
                    discount_pct=discount_pct,
                    net_rial=total_rial,
                ),
            ),
        )
        return CreatedInvoice(
            id=invoice_id,
            customer_id=customer.id,
            customer_name=customer.name,
            service_id=service.id,
            service_name=service.name,
            quantity=quantity,
            unit_rial=service.price_rial,
            discount_pct=discount_pct,
            total_rial=total_rial,
            status="posted",
            issued=issued,
            due=due,
        )

    def list_invoices(
        self,
        branch: str,
        *,
        customer_id: int | None = None,
        customer_name: str | None = None,
        status: str | None = None,
    ) -> list[InvoiceSummary]:
        result = []
        for invoice in self.invoices.values():
            customer = self.customers.get(invoice.customer_id)
            if customer is None or customer.branch != branch:
                continue
            if customer_id is not None and invoice.customer_id != customer_id:
                continue
            if customer_name is not None and invoice.customer_name != customer_name:
                continue
            if status is not None and invoice.status != status:
                continue
            result.append(
                InvoiceSummary(
                    id=invoice.id,
                    customer_id=invoice.customer_id,
                    customer_name=invoice.customer_name,
                    status=invoice.status,
                    issued=invoice.issued,
                    due=invoice.due,
                    total_rial=invoice.total_rial,
                    lines_count=len(invoice.lines),
                )
            )
        return result

    def get_invoice(
        self, invoice_id: int, branch: str
    ) -> InvoiceDetails | None:
        invoice = self.invoices.get(invoice_id)
        if invoice is None:
            return None
        customer = self.customers.get(invoice.customer_id)
        if customer is None or customer.branch != branch:
            return None
        return invoice

    def update_invoice(
        self,
        *,
        invoice_id: int,
        branch: str,
        customer: Customer,
        service: Service,
        quantity: int,
        discount_pct: int,
        issued: date,
        due: date,
        total_rial: int,
    ) -> InvoiceDetails | None:
        existing = self.get_invoice(invoice_id, branch)
        if existing is None or existing.status != "posted":
            return None
        updated = InvoiceDetails(
            id=invoice_id,
            customer_id=customer.id,
            customer_name=customer.name,
            status="posted",
            issued=issued,
            due=due,
            total_rial=total_rial,
            lines=(
                InvoiceLine(
                    service_id=service.id,
                    service_name=service.name,
                    quantity=quantity,
                    unit_rial=service.price_rial,
                    discount_pct=discount_pct,
                    net_rial=total_rial,
                ),
            ),
        )
        self.invoices[invoice_id] = updated
        return updated

    def void_invoice(
        self, invoice_id: int, branch: str
    ) -> InvoiceDetails | None:
        existing = self.get_invoice(invoice_id, branch)
        if existing is None:
            return None
        voided = InvoiceDetails(
            id=existing.id,
            customer_id=existing.customer_id,
            customer_name=existing.customer_name,
            status="void",
            issued=existing.issued,
            due=existing.due,
            total_rial=existing.total_rial,
            lines=existing.lines,
        )
        self.invoices[invoice_id] = voided
        return voided


def _invoicing_repo() -> FakeInvoicingRepository:
    return FakeInvoicingRepository(
        customers={
            1: Customer(id=1, name="آریا گستر", branch=TEHRAN, tier="gold"),
        },
        services={
            1: Service(
                id=1,
                name="اشتراک مالی",
                unit="کاربر در ماه",
                price_rial=3_200_000,
                active=True,
            )
        },
    )


def _hit() -> KnowledgeSearchHit:
    return KnowledgeSearchHit(
        document_id="SAL-02",
        title="تخفیف خدمات",
        body="سقف تخفیف مشتری طلایی ۱۰ درصد است.",
        valid_from=date(2026, 1, 1),
        score=0.85,
    )


def _toolkit(
    *, expert=None, reporting=None, invoicing=None
) -> AssistantToolkit:
    user = expert or make_user(1, "user1", role=Role.SALES_EXPERT, branch=TEHRAN)
    return AssistantToolkit(
        user,
        ask_knowledge=AskKnowledgeBase(
            FakeKnowledgeRepository(hits=[_hit()]),
            StaticEmbedder(),
            min_score=0.1,
        ),
        reporting_repository=reporting or FakeReportingRepository(),
        invoicing_repository=invoicing or _invoicing_repo(),
        clock=lambda: TODAY,
    )


class ScriptedChatModel:
    def __init__(self, turns: list[AssistantTurn]) -> None:
        self.turns = list(turns)
        self.calls: list[tuple[list[ChatMessage], list[ToolDefinition]]] = []

    def complete(self, messages, tools) -> AssistantTurn:
        self.calls.append((list(messages), list(tools)))
        if not self.turns:
            raise AssertionError("model called more times than scripted")
        return self.turns.pop(0)


def test_agent_loop_uses_knowledge_reporting_and_invoice_crud_tools() -> None:
    reporting = FakeReportingRepository()
    invoicing = _invoicing_repo()
    toolkit = _toolkit(reporting=reporting, invoicing=invoicing)
    model = ScriptedChatModel(
        [
            AssistantTurn(
                tool_calls=(
                    ToolCall(
                        id="c1",
                        name="search_knowledge_base",
                        arguments={"question": "سقف تخفیف مشتری طلایی"},
                    ),
                    ToolCall(
                        id="c2",
                        name="get_net_sales",
                        arguments={
                            "start_date": "2026-12-01",
                            "end_date": "2026-12-31",
                        },
                    ),
                )
            ),
            AssistantTurn(
                tool_calls=(
                    ToolCall(
                        id="c3",
                        name="create_invoice",
                        arguments={
                            "customer_name": "آریا گستر",
                            "service_name": "اشتراک مالی",
                            "quantity": 4,
                            "discount_pct": 10,
                        },
                    ),
                )
            ),
            AssistantTurn(
                content="فاکتور ثبت شد و سقف تخفیف طبق [SAL-02] ده درصد است."
            ),
        ]
    )
    agent = RunAssistantAgent(
        model,
        toolkit,
        max_tool_rounds=5,
        clock=lambda: TODAY,
    )
    user = make_user(1, "user1", role=Role.SALES_EXPERT, branch=TEHRAN)

    answer = agent.execute(
        user,
        "برای آریا گستر اشتراک مالی ۴ واحد با تخفیف ۱۰ درصد ثبت کن",
        history=[AgentHistoryMessage(role="user", content="سلام")],
    )

    assert answer.reply.startswith("فاکتور ثبت شد")
    assert [hit.document_id for hit in answer.sources] == ["SAL-02"]
    assert [trace.name for trace in answer.tool_calls] == [
        "search_knowledge_base",
        "get_net_sales",
        "create_invoice",
    ]
    assert all(trace.ok for trace in answer.tool_calls)
    assert reporting.branch_requests == [TEHRAN]
    assert len(invoicing.invoices) == 1
    invoice = next(iter(invoicing.invoices.values()))
    assert invoice.customer_id == 1
    assert invoice.lines[0].quantity == 4
    assert invoice.lines[0].discount_pct == 10
    assert invoice.total_rial == calculate_net_amount_rial(4, 3_200_000, 10)
    assert all(tool.name in {d.name for d in model.calls[0][1]} for tool in model.calls[0][1])
    assert any(
        message.role == "tool" and message.name == "create_invoice"
        for message in model.calls[2][0]
    )


def test_toolkit_customer_crud_and_branch_isolation() -> None:
    invoicing = _invoicing_repo()
    toolkit = _toolkit(invoicing=invoicing)

    created = toolkit.execute(
        "create_customer", {"name": "مشتری جدید", "tier": "gold"}
    )
    assert created.ok
    customer_id = created.data["id"]
    assert created.data["branch"] == TEHRAN
    assert created.data["tier"] == "gold"

    listed = toolkit.execute("list_customers", {"search": "مشتری جدید"})
    assert listed.ok and listed.data["count"] == 1

    updated = toolkit.execute(
        "update_customer", {"customer_id": customer_id, "tier": "standard"}
    )
    assert updated.ok and updated.data["tier"] == "standard"

    deleted = toolkit.execute("delete_customer", {"customer_id": customer_id})
    assert deleted.ok and deleted.data["deleted"] is True

    isfahan_toolkit = _toolkit(
        expert=make_user(3, "user3", role=Role.SALES_EXPERT, branch="اصفهان"),
        invoicing=invoicing,
    )
    failed = isfahan_toolkit.execute("get_customer", {"customer_id": 1})
    assert not failed.ok  # other branch's user cannot read Tehran customer
    assert "not found" in failed.data["error"].lower()


def test_toolkit_invoice_list_update_and_void() -> None:
    invoicing = _invoicing_repo()
    toolkit = _toolkit(invoicing=invoicing)
    created = toolkit.execute(
        "create_invoice",
        {
            "customer_id": 1,
            "service_id": 1,
            "quantity": 2,
            "discount_pct": 5,
        },
    )
    assert created.ok
    invoice_id = created.data["id"]

    listed = toolkit.execute("list_invoices", {"customer_id": 1})
    assert listed.ok and listed.data["count"] == 1

    updated = toolkit.execute(
        "update_invoice",
        {"invoice_id": invoice_id, "quantity": 3, "discount_pct": 10},
    )
    assert updated.ok
    assert updated.data["lines"][0]["quantity"] == 3
    assert updated.data["total_rial"] == calculate_net_amount_rial(3, 3_200_000, 10)

    voided = toolkit.execute("delete_invoice", {"invoice_id": invoice_id})
    assert voided.ok and voided.data["status"] == "void"

    fetched = toolkit.execute("get_invoice", {"invoice_id": invoice_id})
    assert fetched.ok and fetched.data["status"] == "void"


def test_toolkit_reporting_tools_use_authenticated_branch() -> None:
    reporting = FakeReportingRepository()
    toolkit = _toolkit(reporting=reporting)

    result = toolkit.execute(
        "get_active_customers", {"reference_date": "2026-12-31"}
    )
    assert result.ok
    assert result.data["active_customers_count"] == 42
    assert result.data["period_start"] == "2026-10-03"
    assert reporting.branch_requests[-1] == TEHRAN

    comparison = toolkit.execute(
        "compare_monthly_net_sales",
        {"first_month": "2026-11", "second_month": "2026-12"},
    )
    assert comparison.ok
    assert comparison.data["comparison"]["change_rial"] == 20


def test_agent_requires_view_permission_and_non_empty_message() -> None:
    model = ScriptedChatModel([])
    toolkit = _toolkit()
    agent = RunAssistantAgent(model, toolkit)
    inactive = make_user(is_active=False)

    with pytest.raises(PermissionDenied):
        agent.execute(inactive, "سلام")
    with pytest.raises(ValueError, match="must not be empty"):
        agent.execute(make_user(1), "   ")
    assert model.calls == []


def test_agent_returns_fallback_after_max_tool_rounds() -> None:
    class LoopingModel:
        def complete(self, messages, tools):
            return AssistantTurn(
                tool_calls=(
                    ToolCall(
                        id="loop",
                        name="get_branch_overview",
                        arguments={},
                    ),
                )
            )

    model = LoopingModel()
    agent = RunAssistantAgent(model, _toolkit(), max_tool_rounds=2)
    answer = agent.execute(make_user(1), "نمای کلی")
    assert len(answer.tool_calls) == 2
    assert "پایان" in answer.reply


def test_toolkit_logs_successful_and_failed_tool_calls(caplog) -> None:
    caplog.set_level(logging.INFO, logger="erp.agent")
    invoicing = _invoicing_repo()
    toolkit = _toolkit(invoicing=invoicing)

    created = toolkit.execute(
        "create_customer", {"name": "مشتری ثبت‌شده", "tier": "gold"}
    )
    assert created.ok

    records = [r for r in caplog.records if r.name == "erp.agent.tools"]
    started = [r.getMessage() for r in records if "agent tool call started" in r.getMessage()]
    succeeded = [
        r.getMessage() for r in records if "agent tool call succeeded" in r.getMessage()
    ]
    assert any(
        "tool=create_customer" in msg
        and "user_id=1" in msg
        and f"branch={TEHRAN}" in msg
        and "مشتری ثبت‌شده" in msg
        for msg in started
    )
    assert any(
        "tool=create_customer" in msg
        and "result=" in msg
        and "gold" in msg
        and "duration_ms=" in msg
        for msg in succeeded
    )

    caplog.clear()
    failed = toolkit.execute("get_customer", {"customer_id": 99999})
    assert not failed.ok
    failed_records = [
        r
        for r in caplog.records
        if r.name == "erp.agent.tools" and r.levelno == logging.WARNING
    ]
    assert any(
        "agent tool call failed" in r.getMessage()
        and "tool=get_customer" in r.getMessage()
        and "customer not found" in r.getMessage()
        and "customer_id" in r.getMessage()
        and f"branch={TEHRAN}" in r.getMessage()
        for r in failed_records
    )

    caplog.clear()
    unknown = toolkit.execute("no_such_tool", {"x": 1})
    assert not unknown.ok
    assert any(
        r.levelno == logging.WARNING
        and "agent tool call failed" in r.getMessage()
        and "tool=no_such_tool" in r.getMessage()
        and "unknown tool" in r.getMessage()
        for r in caplog.records
        if r.name == "erp.agent.tools"
    )


def test_agent_logs_request_and_dispatched_tool_calls(caplog) -> None:
    caplog.set_level(logging.INFO, logger="erp.agent")
    toolkit = _toolkit()
    model = ScriptedChatModel(
        [
            AssistantTurn(
                tool_calls=(
                    ToolCall(
                        id="call-1",
                        name="get_active_customers",
                        arguments={"reference_date": "2026-12-31"},
                    ),
                )
            ),
            AssistantTurn(content="تعداد مشتریان فعال مشخص شد."),
        ]
    )
    agent = RunAssistantAgent(model, toolkit, clock=lambda: TODAY)
    answer = agent.execute(make_user(1), "مشتریان فعال را بگو")
    assert answer.reply == "تعداد مشتریان فعال مشخص شد."

    messages = [r.getMessage() for r in caplog.records if r.name.startswith("erp.agent")]
    assert any(
        "agent request started" in msg
        and "user_id=1" in msg
        and f"branch={TEHRAN}" in msg
        and "message_length=" in msg
        for msg in messages
    )
    assert any(
        "agent model turn completed" in msg and "tool_calls=1" in msg
        for msg in messages
    )
    assert any(
        "agent tool call dispatched" in msg
        and "tool=get_active_customers" in msg
        and "call_id=call-1" in msg
        for msg in messages
    )
    assert any(
        "agent tool call succeeded" in msg
        and "tool=get_active_customers" in msg
        and "active_customers_count" in msg
        for msg in messages
    )
    assert any(
        "agent request completed" in msg
        and "rounds=2" in msg
        and "tool_calls=1" in msg
        for msg in messages
    )


def test_agent_logs_max_tool_rounds_and_model_failures(caplog) -> None:
    caplog.set_level(logging.INFO, logger="erp.agent")

    class LoopingModel:
        def complete(self, messages, tools):
            return AssistantTurn(
                tool_calls=(
                    ToolCall(
                        id="loop",
                        name="get_branch_overview",
                        arguments={},
                    ),
                )
            )

    agent = RunAssistantAgent(LoopingModel(), _toolkit(), max_tool_rounds=2)
    agent.execute(make_user(1), "نمای کلی")
    assert any(
        r.name == "erp.agent"
        and r.levelno == logging.WARNING
        and "agent max tool rounds reached" in r.getMessage()
        for r in caplog.records
    )

    class FailingModel:
        def complete(self, messages, tools):
            raise RuntimeError("upstream down")

    caplog.clear()
    with pytest.raises(RuntimeError, match="upstream down"):
        RunAssistantAgent(FailingModel(), _toolkit()).execute(
            make_user(1), "سلام"
        )
    assert any(
        r.name == "erp.agent"
        and r.levelno == logging.ERROR
        and "agent model call failed" in r.getMessage()
        and "round=1" in r.getMessage()
        for r in caplog.records
    )
