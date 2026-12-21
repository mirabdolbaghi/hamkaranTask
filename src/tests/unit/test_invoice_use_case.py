from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

import pytest

from erp.application.invoicing.dto import CreatedInvoice, CreateInvoiceCommand
from erp.application.invoicing.service import CreateInvoice
from erp.domain.identity.errors import PermissionDenied
from erp.domain.identity.models import Role
from erp.domain.invoicing.errors import (
    CustomerNotFound,
    DiscountExceedsLimit,
    InvalidDueDate,
    InvalidQuantity,
    ServiceInactive,
    ServiceNotFound,
)
from erp.domain.invoicing.models import Customer, Service, calculate_net_amount_rial
from tests.support import ISFAHAN, TEHRAN, make_user

TODAY = date(2026, 12, 31)


@dataclass
class FakeInvoiceRepository:
    customers: dict[int, Customer] = field(default_factory=dict)
    services: dict[int, Service] = field(default_factory=dict)
    created: list[CreatedInvoice] = field(default_factory=list)
    _next_id: int = 7000

    def get_customer(self, customer_id: int) -> Customer | None:
        return self.customers.get(customer_id)

    def get_customer_by_name(self, customer_name: str) -> Customer | None:
        return next(
            (c for c in self.customers.values() if c.name == customer_name),
            None,
        )

    def get_service(self, service_id: int) -> Service | None:
        return self.services.get(service_id)

    def get_service_by_name(self, service_name: str) -> Service | None:
        return next(
            (s for s in self.services.values() if s.name == service_name),
            None,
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
        invoice = CreatedInvoice(
            id=self._next_id,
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
        self._next_id += 1
        self.created.append(invoice)
        return invoice


def _repo() -> FakeInvoiceRepository:
    return FakeInvoiceRepository(
        customers={
            1: Customer(id=1, name="Aria", branch=TEHRAN, tier="gold"),
            2: Customer(id=2, name="Standard", branch=TEHRAN, tier="standard"),
            3: Customer(id=3, name="Isfahan", branch=ISFAHAN, tier="gold"),
        },
        services={
            1: Service(
                id=1,
                name="Financial Subscription",
                unit="user-month",
                price_rial=3_200_000,
                active=True,
            ),
            8: Service(
                id=8,
                name="Legacy Support",
                unit="month",
                price_rial=51_000_000,
                active=False,
            ),
        },
    )


def _expert():
    return make_user(1, "user1", role=Role.SALES_EXPERT, branch=TEHRAN)


def test_create_invoice_uses_current_price_and_default_discount() -> None:
    repo = _repo()

    invoice = CreateInvoice(repo, clock=lambda: TODAY).execute(
        _expert(),
        CreateInvoiceCommand(customer_id=1, service_id=1, quantity=4),
    )

    assert invoice.customer_id == 1
    assert invoice.service_id == 1
    assert invoice.quantity == 4
    assert invoice.unit_rial == 3_200_000
    assert invoice.discount_pct == 0
    assert invoice.total_rial == 12_800_000
    assert invoice.status == "posted"
    assert invoice.issued == TODAY
    assert invoice.due == TODAY + timedelta(days=30)
    assert repo.created == [invoice]


def test_create_invoice_can_resolve_customer_and_service_by_name() -> None:
    repo = _repo()

    invoice = CreateInvoice(repo, clock=lambda: TODAY).execute(
        _expert(),
        CreateInvoiceCommand(
            customer_name="Aria",
            service_name="Financial Subscription",
            quantity=10,
            discount_pct=10,
        ),
    )

    assert invoice.customer_id == 1
    assert invoice.customer_name == "Aria"
    assert invoice.service_id == 1
    assert invoice.service_name == "Financial Subscription"
    assert invoice.total_rial == 28_800_000


def test_mismatched_customer_or_service_name_is_rejected() -> None:
    repo = _repo()
    use_case = CreateInvoice(repo, clock=lambda: TODAY)

    with pytest.raises(CustomerNotFound):
        use_case.execute(
            _expert(),
            CreateInvoiceCommand(
                customer_id=1,
                customer_name="Other Name",
                service_id=1,
                quantity=1,
            ),
        )
    with pytest.raises(ServiceNotFound):
        use_case.execute(
            _expert(),
            CreateInvoiceCommand(
                customer_id=1,
                service_id=1,
                service_name="Other Service",
                quantity=1,
            ),
        )

    assert repo.created == []


def test_gold_customer_can_receive_ten_percent_discount() -> None:
    repo = _repo()

    invoice = CreateInvoice(repo, clock=lambda: TODAY).execute(
        _expert(),
        CreateInvoiceCommand(
            customer_id=1, service_id=1, quantity=10, discount_pct=10
        ),
    )

    assert invoice.total_rial == 28_800_000
    assert invoice.discount_pct == 10


@pytest.mark.parametrize(
    ("customer_id", "discount_pct", "max_pct"),
    [(1, 11, 10), (2, 6, 5)],
)
def test_discount_above_customer_tier_limit_is_rejected(
    customer_id: int,
    discount_pct: int,
    max_pct: int,
) -> None:
    repo = _repo()

    with pytest.raises(DiscountExceedsLimit) as excinfo:
        CreateInvoice(repo, clock=lambda: TODAY).execute(
            _expert(),
            CreateInvoiceCommand(
                customer_id=customer_id,
                service_id=1,
                quantity=1,
                discount_pct=discount_pct,
            ),
        )

    assert excinfo.value.max_pct == max_pct
    assert repo.created == []


def test_standard_customer_can_receive_five_percent_discount() -> None:
    repo = _repo()

    invoice = CreateInvoice(repo, clock=lambda: TODAY).execute(
        _expert(),
        CreateInvoiceCommand(
            customer_id=2, service_id=1, quantity=2, discount_pct=5
        ),
    )

    assert invoice.total_rial == calculate_net_amount_rial(2, 3_200_000, 5)


def test_analyst_and_inactive_users_cannot_create_invoice() -> None:
    repo = _repo()
    use_case = CreateInvoice(repo, clock=lambda: TODAY)
    command = CreateInvoiceCommand(customer_id=1, service_id=1, quantity=1)

    with pytest.raises(PermissionDenied):
        use_case.execute(
            make_user(2, "user2", role=Role.ANALYST, branch=TEHRAN), command
        )
    with pytest.raises(PermissionDenied):
        use_case.execute(make_user(is_active=False), command)

    assert repo.created == []


def test_customer_in_another_branch_is_not_found() -> None:
    repo = _repo()

    with pytest.raises(CustomerNotFound):
        CreateInvoice(repo, clock=lambda: TODAY).execute(
            make_user(3, "user3", role=Role.SALES_EXPERT, branch=ISFAHAN),
            CreateInvoiceCommand(customer_id=1, service_id=1, quantity=1),
        )

    assert repo.created == []


def test_unknown_customer_and_service_are_rejected() -> None:
    repo = _repo()
    use_case = CreateInvoice(repo, clock=lambda: TODAY)

    with pytest.raises(CustomerNotFound):
        use_case.execute(
            _expert(),
            CreateInvoiceCommand(customer_id=999, service_id=1, quantity=1),
        )
    with pytest.raises(ServiceNotFound):
        use_case.execute(
            _expert(),
            CreateInvoiceCommand(customer_id=1, service_id=999, quantity=1),
        )

    assert repo.created == []


def test_inactive_service_is_rejected() -> None:
    repo = _repo()

    with pytest.raises(ServiceInactive):
        CreateInvoice(repo, clock=lambda: TODAY).execute(
            _expert(),
            CreateInvoiceCommand(customer_id=1, service_id=8, quantity=1),
        )

    assert repo.created == []


def test_non_positive_quantity_is_rejected() -> None:
    repo = _repo()

    with pytest.raises(InvalidQuantity):
        CreateInvoice(repo, clock=lambda: TODAY).execute(
            _expert(),
            CreateInvoiceCommand(customer_id=1, service_id=1, quantity=0),
        )

    assert repo.created == []


def test_due_date_before_issue_date_is_rejected() -> None:
    repo = _repo()

    with pytest.raises(InvalidDueDate):
        CreateInvoice(repo, clock=lambda: TODAY).execute(
            _expert(),
            CreateInvoiceCommand(
                customer_id=1,
                service_id=1,
                quantity=1,
                due_date=TODAY - timedelta(days=1),
            ),
        )

    assert repo.created == []
