from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import pytest
from fastapi.testclient import TestClient

from erp.application.invoicing.dto import CreatedInvoice
from erp.application.invoicing.service import CreateInvoice
from erp.domain.invoicing.models import Customer, Service
from erp.presentation.api.dependencies import get_create_invoice_use_case
from tests.support import (
    ISFAHAN,
    MSG_INVALID_SESSION,
    MSG_PERMISSION_DENIED,
    PASSWORD,
    TEHRAN,
)

TODAY = date(2026, 12, 31)


@dataclass
class ApiFakeInvoiceRepository:
    customers: dict[int, Customer] = field(default_factory=dict)
    services: dict[int, Service] = field(default_factory=dict)
    created: list[CreatedInvoice] = field(default_factory=list)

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
            id=7001,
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
        self.created.append(invoice)
        return invoice


@pytest.fixture
def invoice_repo() -> ApiFakeInvoiceRepository:
    return ApiFakeInvoiceRepository(
        customers={
            1: Customer(id=1, name="Aria", branch=TEHRAN, tier="gold"),
            3: Customer(id=3, name="Other", branch=ISFAHAN, tier="gold"),
        },
        services={
            1: Service(
                id=1,
                name="Financial Subscription",
                unit="user-month",
                price_rial=3_200_000,
                active=True,
            ),
        },
    )


@pytest.fixture
def invoice_api(api_app, invoice_repo: ApiFakeInvoiceRepository):
    api_app.dependency_overrides[get_create_invoice_use_case] = lambda: CreateInvoice(
        invoice_repo, clock=lambda: TODAY
    )
    return api_app


def _login(client: TestClient, username: str) -> None:
    response = client.post(
        "/api/auth/login", json={"username": username, "password": PASSWORD}
    )
    assert response.status_code == 200


def test_create_invoice_requires_authentication(invoice_api) -> None:
    with TestClient(invoice_api) as client:
        response = client.post(
            "/api/invoices",
            json={"customer_id": 1, "service_id": 1, "quantity": 1},
        )

    assert response.status_code == 401
    assert response.json() == {"detail": MSG_INVALID_SESSION}


def test_sales_expert_creates_invoice(invoice_api, invoice_repo) -> None:
    with TestClient(invoice_api) as client:
        _login(client, "user1")
        response = client.post(
            "/api/invoices",
            json={
                "customer_id": 1,
                "service_id": 1,
                "quantity": 10,
                "discount_pct": 10,
            },
        )

    assert response.status_code == 201
    assert response.json() == {
        "id": 7001,
        "customer_id": 1,
        "customer_name": "Aria",
        "service_id": 1,
        "service_name": "Financial Subscription",
        "quantity": 10,
        "unit_rial": 3_200_000,
        "discount_pct": 10,
        "total_rial": 28_800_000,
        "status": "posted",
        "issued": "2026-12-31",
        "due": "2027-01-30",
    }
    assert len(invoice_repo.created) == 1


def test_create_invoice_by_customer_and_service_names(
    invoice_api, invoice_repo
) -> None:
    with TestClient(invoice_api) as client:
        _login(client, "user1")
        response = client.post(
            "/api/invoices",
            json={
                "customer_name": "Aria",
                "service_name": "Financial Subscription",
                "quantity": 10,
                "discount_pct": 10,
            },
        )

    assert response.status_code == 201
    assert response.json()["customer_id"] == 1
    assert response.json()["service_id"] == 1
    assert response.json()["total_rial"] == 28_800_000
    assert len(invoice_repo.created) == 1


def test_create_invoice_requires_customer_and_service_identifier(
    invoice_api,
) -> None:
    with TestClient(invoice_api) as client:
        _login(client, "user1")
        for payload in (
            {"quantity": 1},
            {"customer_id": 1, "quantity": 1},
            {"service_id": 1, "quantity": 1},
        ):
            response = client.post("/api/invoices", json=payload)
            assert response.status_code == 422


def test_analyst_cannot_create_invoice(invoice_api, invoice_repo) -> None:
    with TestClient(invoice_api) as client:
        _login(client, "user2")
        response = client.post(
            "/api/invoices",
            json={"customer_id": 1, "service_id": 1, "quantity": 1},
        )

    assert response.status_code == 403
    assert response.json() == {"detail": MSG_PERMISSION_DENIED}
    assert invoice_repo.created == []


def test_request_validation_rejects_bad_quantity_and_discount(invoice_api) -> None:
    with TestClient(invoice_api) as client:
        _login(client, "user1")
        for payload in (
            {"customer_id": 1, "service_id": 1, "quantity": 0},
            {"customer_id": 1, "service_id": 1, "quantity": -2},
            {"customer_id": 1, "service_id": 1, "quantity": 1, "discount_pct": -1},
            {"customer_id": 1, "service_id": 1, "quantity": 1, "discount_pct": 101},
        ):
            response = client.post("/api/invoices", json=payload)
            assert response.status_code == 422


def test_discount_limit_and_branch_isolation_errors(invoice_api, invoice_repo) -> None:
    with TestClient(invoice_api) as client:
        _login(client, "user1")
        discount_response = client.post(
            "/api/invoices",
            json={
                "customer_id": 1,
                "service_id": 1,
                "quantity": 1,
                "discount_pct": 11,
            },
        )
        branch_response = client.post(
            "/api/invoices",
            json={"customer_id": 3, "service_id": 1, "quantity": 1},
        )

    assert discount_response.status_code == 422
    assert "10" in discount_response.json()["detail"]
    assert branch_response.status_code == 404
    assert invoice_repo.created == []
