from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass(frozen=True, slots=True)
class InvoiceCommand:
    """Shared optional fields for creating and updating an invoice."""

    customer_id: int | None = None
    service_id: int | None = None
    quantity: int = 0
    customer_name: str | None = None
    service_name: str | None = None
    discount_pct: int = 0
    due_date: date | None = None


@dataclass(frozen=True, slots=True)
class CreateInvoiceCommand(InvoiceCommand):
    pass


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
class UpdateInvoiceCommand(InvoiceCommand):
    invoice_id: int = field(kw_only=True)
    quantity: int | None = None
    discount_pct: int | None = None


@dataclass(frozen=True, slots=True)
class InvoiceLine:
    service_id: int
    service_name: str
    quantity: int
    unit_rial: int
    discount_pct: int
    net_rial: int


@dataclass(frozen=True, slots=True)
class InvoiceRecord:
    """Common header fields for listed and detailed invoices."""

    id: int
    customer_id: int
    customer_name: str
    status: str
    issued: date
    due: date
    total_rial: int


@dataclass(frozen=True, slots=True)
class InvoiceSummary(InvoiceRecord):
    lines_count: int


@dataclass(frozen=True, slots=True)
class InvoiceDetails(InvoiceRecord):
    lines: tuple[InvoiceLine, ...] = ()
