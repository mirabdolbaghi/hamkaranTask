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
