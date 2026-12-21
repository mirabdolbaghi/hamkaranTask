from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True, slots=True)
class CreateInvoiceCommand:
    customer_id: int | None = None
    service_id: int | None = None
    quantity: int = 0
    customer_name: str | None = None
    service_name: str | None = None
    discount_pct: int = 0
    due_date: date | None = None


@dataclass(frozen=True, slots=True)
class CreatedInvoice:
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
    

@dataclass(frozen=True, slots=True)
class CreateCustomerCommand:
    name: str
    tier: str = "standard"


@dataclass(frozen=True, slots=True)
class UpdateCustomerCommand:
    customer_id: int
    name: str | None = None
    tier: str | None = None


@dataclass(frozen=True, slots=True)
class UpdateInvoiceCommand:
    invoice_id: int
    customer_id: int | None = None
    customer_name: str | None = None
    service_id: int | None = None
    service_name: str | None = None
    quantity: int | None = None
    discount_pct: int | None = None
    due_date: date | None = None


@dataclass(frozen=True, slots=True)
class InvoiceLine:
    service_id: int
    service_name: str
    quantity: int
    unit_rial: int
    discount_pct: int
    net_rial: int


@dataclass(frozen=True, slots=True)
class InvoiceSummary:
    id: int
    customer_id: int
    customer_name: str
    status: str
    issued: date
    due: date
    total_rial: int
    lines_count: int


@dataclass(frozen=True, slots=True)
class InvoiceDetails:
    id: int
    customer_id: int
    customer_name: str
    status: str
    issued: date
    due: date
    total_rial: int
    lines: tuple[InvoiceLine, ...] = ()
