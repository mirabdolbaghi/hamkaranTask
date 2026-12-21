from __future__ import annotations

from datetime import date
from typing import Protocol

from erp.domain.invoicing.models import Customer, Service

from .dto import (
    CreatedInvoice,
    InvoiceDetails,
    InvoiceLine,
    InvoiceSummary,
)


class InvoiceRepository(Protocol):
    def get_customer(self, customer_id: int) -> Customer | None: ...

    def get_customer_by_name(self, customer_name: str) -> Customer | None: ...

    def get_service(self, service_id: int) -> Service | None: ...

    def get_service_by_name(self, service_name: str) -> Service | None: ...

    def create_invoice(
        self,
        *,
        customer: Customer,
        service: Service,
        quantity: int,
        discount_pct: int,
        issued: date,
        due: date,
    ) -> CreatedInvoice: ...


class CustomerRepository(Protocol):
    def get_customer(self, customer_id: int) -> Customer | None: ...

    def list_customers(
        self, branch: str, search: str | None = None
    ) -> list[Customer]: ...

    def create_customer(
        self, *, name: str, branch: str, tier: str
    ) -> Customer: ...

    def update_customer(
        self,
        *,
        customer_id: int,
        branch: str,
        name: str | None,
        tier: str | None,
    ) -> Customer | None: ...

    def delete_customer(self, customer_id: int, branch: str) -> bool: ...


class InvoiceManagementRepository(Protocol):
    def list_invoices(
        self,
        branch: str,
        *,
        customer_id: int | None = None,
        customer_name: str | None = None,
        status: str | None = None,
    ) -> list[InvoiceSummary]: ...

    def get_invoice(
        self, invoice_id: int, branch: str
    ) -> InvoiceDetails | None: ...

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
    ) -> InvoiceDetails | None: ...

    def void_invoice(
        self, invoice_id: int, branch: str
    ) -> InvoiceDetails | None: ...


class InvoicingRepository(
    InvoiceRepository, CustomerRepository, InvoiceManagementRepository, Protocol
):
    """Combined invoicing port implemented by the PostgreSQL adapter."""
