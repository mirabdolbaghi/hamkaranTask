from __future__ import annotations

from datetime import date
from typing import Protocol

from erp.domain.invoicing.models import Customer, Service

from .dto import CreatedInvoice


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
        total_rial: int,
    ) -> CreatedInvoice: ...
