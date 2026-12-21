from __future__ import annotations

from fastapi import APIRouter, Depends, status

from erp.application.invoicing.dto import CreateInvoiceCommand
from erp.application.invoicing.service import CreateInvoice
from erp.domain.identity.models import User
from erp.presentation.api.dependencies import (
    get_create_invoice_use_case,
    get_current_user,
)
from erp.presentation.api.schemas import InvoiceCreateRequest, InvoiceResponse

router = APIRouter(prefix="/api", tags=["invoices"])


@router.post(
    "/invoices",
    response_model=InvoiceResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_invoice(
    payload: InvoiceCreateRequest,
    user: User = Depends(get_current_user),
    use_case: CreateInvoice = Depends(get_create_invoice_use_case),
) -> InvoiceResponse:
    invoice = use_case.execute(
        user,
        CreateInvoiceCommand(
            customer_id=payload.customer_id,
            customer_name=payload.customer_name,
            service_id=payload.service_id,
            service_name=payload.service_name,
            quantity=payload.quantity,
            discount_pct=payload.discount_pct,
            due_date=payload.due_date,
        ),
    )
    return InvoiceResponse.from_dto(invoice)
