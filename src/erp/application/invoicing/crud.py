"""CRUD use cases for customers and invoices."""

from __future__ import annotations

from erp.application.identity.authorization import ensure_permission
from erp.domain.identity.models import Permission, User
from erp.domain.invoicing.errors import (
    CustomerHasInvoices,
    CustomerNotFound,
    DiscountExceedsLimit,
    InvalidCustomerName,
    InvalidCustomerTier,
    InvalidDiscount,
    InvalidDueDate,
    InvalidInvoiceLine,
    InvalidQuantity,
    InvoiceNotEditable,
    InvoiceNotFound,
    ServiceInactive,
    ServiceNotFound,
)
from erp.domain.invoicing.models import (
    CUSTOMER_TIERS,
    Customer,
    Service,
    calculate_net_amount_rial,
)

from .dto import (
    CreateCustomerCommand,
    InvoiceDetails,
    InvoiceSummary,
    UpdateCustomerCommand,
    UpdateInvoiceCommand,
)
from .ports import CustomerRepository, InvoiceRepository, InvoiceManagementRepository


def _clean_name(value: str, *, field: str = "name") -> str:
    cleaned = value.strip()
    if not cleaned:
        raise InvalidCustomerName(f"{field} must not be empty")
    return cleaned


def _clean_tier(value: str) -> str:
    tier = value.strip().lower()
    if tier not in CUSTOMER_TIERS:
        raise InvalidCustomerTier(f"unsupported customer tier: {value!r}")
    return tier


class ListCustomers:
    def __init__(self, repository: CustomerRepository) -> None:
        self._repository = repository

    def execute(self, user: User, *, search: str | None = None) -> list[Customer]:
        ensure_permission(user, Permission.VIEW_REPORTS)
        cleaned = search.strip() if search else None
        return self._repository.list_customers(user.branch, cleaned or None)


class GetCustomer:
    def __init__(self, repository: CustomerRepository) -> None:
        self._repository = repository

    def execute(self, user: User, customer_id: int) -> Customer:
        ensure_permission(user, Permission.VIEW_REPORTS)
        customer = self._repository.get_customer(customer_id)
        if customer is None or not user.can_access_branch(customer.branch):
            raise CustomerNotFound(customer_id)
        return customer


class CreateCustomer:
    def __init__(self, repository: CustomerRepository) -> None:
        self._repository = repository

    def execute(
        self, user: User, command: CreateCustomerCommand
    ) -> Customer:
        ensure_permission(user, Permission.MANAGE_PROFORMAS)
        name = _clean_name(command.name)
        tier = _clean_tier(command.tier or "standard")
        return self._repository.create_customer(
            name=name, branch=user.branch, tier=tier
        )


class UpdateCustomer:
    def __init__(self, repository: CustomerRepository) -> None:
        self._repository = repository

    def execute(
        self, user: User, command: UpdateCustomerCommand
    ) -> Customer:
        ensure_permission(user, Permission.MANAGE_PROFORMAS)
        existing = self._repository.get_customer(command.customer_id)
        if existing is None or not user.can_access_branch(existing.branch):
            raise CustomerNotFound(command.customer_id)
        name = (
            _clean_name(command.name)
            if command.name is not None
            else None
        )
        tier = (
            _clean_tier(command.tier)
            if command.tier is not None
            else None
        )
        updated = self._repository.update_customer(
            customer_id=command.customer_id,
            branch=user.branch,
            name=name,
            tier=tier,
        )
        if updated is None:
            raise CustomerNotFound(command.customer_id)
        return updated


class DeleteCustomer:
    def __init__(self, repository: CustomerRepository) -> None:
        self._repository = repository

    def execute(self, user: User, customer_id: int) -> None:
        ensure_permission(user, Permission.MANAGE_PROFORMAS)
        existing = self._repository.get_customer(customer_id)
        if existing is None or not user.can_access_branch(existing.branch):
            raise CustomerNotFound(customer_id)
        if not self._repository.delete_customer(customer_id, user.branch):
            raise CustomerNotFound(customer_id)


class ListInvoices:
    def __init__(self, repository: InvoiceManagementRepository) -> None:
        self._repository = repository

    def execute(
        self,
        user: User,
        *,
        customer_id: int | None = None,
        customer_name: str | None = None,
        status: str | None = None,
    ) -> list[InvoiceSummary]:
        ensure_permission(user, Permission.VIEW_REPORTS)
        cleaned_name = customer_name.strip() if customer_name else None
        cleaned_status = status.strip().lower() if status else None
        if cleaned_status is not None and cleaned_status not in {"posted", "void"}:
            raise ValueError("status must be 'posted' or 'void'")
        return self._repository.list_invoices(
            user.branch,
            customer_id=customer_id,
            customer_name=cleaned_name or None,
            status=cleaned_status,
        )


class GetInvoice:
    def __init__(self, repository: InvoiceManagementRepository) -> None:
        self._repository = repository

    def execute(self, user: User, invoice_id: int) -> InvoiceDetails:
        ensure_permission(user, Permission.VIEW_REPORTS)
        invoice = self._repository.get_invoice(invoice_id, user.branch)
        if invoice is None:
            raise InvoiceNotFound(invoice_id)
        return invoice


class UpdateInvoice:
    """Update an existing posted invoice in the caller's branch.

    The invoice keeps its issue date and is rewritten with a single line for
    the requested service and quantity, mirroring the create-invoice input.
    """

    def __init__(
        self,
        repository: InvoiceManagementRepository,
        resolution_repository: InvoiceRepository,
    ) -> None:
        self._repository = repository
        self._resolution = resolution_repository

    def execute(
        self, user: User, command: UpdateInvoiceCommand
    ) -> InvoiceDetails:
        ensure_permission(user, Permission.MANAGE_PROFORMAS)
        invoice = self._repository.get_invoice(command.invoice_id, user.branch)
        if invoice is None:
            raise InvoiceNotFound(command.invoice_id)
        if invoice.status != "posted":
            raise InvoiceNotEditable(command.invoice_id)

        customer = self._resolve_customer(user, command, invoice)
        service = self._resolve_service(command, invoice)
        existing_line = invoice.lines[0] if invoice.lines else None
        quantity = (
            command.quantity
            if command.quantity is not None
            else (existing_line.quantity if existing_line else 0)
        )
        discount_pct = (
            command.discount_pct
            if command.discount_pct is not None
            else (existing_line.discount_pct if existing_line else 0)
        )
        if quantity <= 0:
            raise InvalidQuantity("quantity must be a positive integer")
        if discount_pct < 0 or discount_pct > 100:
            raise InvalidDiscount("discount_pct must be between 0 and 100")
        max_discount = customer.max_discount_pct()
        if discount_pct > max_discount:
            raise DiscountExceedsLimit(discount_pct, max_discount)

        due = command.due_date if command.due_date is not None else invoice.due
        if due < invoice.issued:
            raise InvalidDueDate(invoice.issued, due)
        total_rial = calculate_net_amount_rial(
            quantity, service.price_rial, discount_pct
        )
        updated = self._repository.update_invoice(
            invoice_id=invoice.id,
            branch=user.branch,
            customer=customer,
            service=service,
            quantity=quantity,
            discount_pct=discount_pct,
            issued=invoice.issued,
            due=due,
            total_rial=total_rial,
        )
        if updated is None:
            raise InvoiceNotFound(command.invoice_id)
        return updated

    def _resolve_customer(
        self,
        user: User,
        command: UpdateInvoiceCommand,
        invoice: InvoiceDetails,
    ) -> Customer:
        customer_name = (
            command.customer_name.strip() if command.customer_name else None
        )
        if command.customer_id is not None:
            customer = self._resolution.get_customer(command.customer_id)
            if customer is None:
                raise CustomerNotFound(command.customer_id)
            if customer_name is not None and customer.name != customer_name:
                raise CustomerNotFound(command.customer_id)
        elif customer_name:
            customer = self._resolution.get_customer_by_name(customer_name)
            if customer is None:
                raise CustomerNotFound(customer_name)
        else:
            customer = self._resolution.get_customer(invoice.customer_id)
            if customer is None:
                raise CustomerNotFound(invoice.customer_id)
        if not user.can_access_branch(customer.branch):
            raise CustomerNotFound(customer.id)
        return customer

    def _resolve_service(
        self,
        command: UpdateInvoiceCommand,
        invoice: InvoiceDetails,
    ) -> Service:
        service_name = (
            command.service_name.strip() if command.service_name else None
        )
        service_id = command.service_id
        if service_id is not None:
            service = self._resolution.get_service(service_id)
            if service is None:
                raise ServiceNotFound(service_id)
            if service_name is not None and service.name != service_name:
                raise ServiceNotFound(service_id)
        elif service_name:
            service = self._resolution.get_service_by_name(service_name)
            if service is None:
                raise ServiceNotFound(service_name)
        else:
            if not invoice.lines:
                raise InvalidInvoiceLine(invoice.id)
            service_id = invoice.lines[0].service_id
            service = self._resolution.get_service(service_id)
            if service is None:
                raise ServiceNotFound(service_id)
        if not service.active:
            raise ServiceInactive(service.id)
        return service


class VoidInvoice:
    """Cancel (void) a posted invoice without deleting its history."""

    def __init__(self, repository: InvoiceManagementRepository) -> None:
        self._repository = repository

    def execute(self, user: User, invoice_id: int) -> InvoiceDetails:
        ensure_permission(user, Permission.MANAGE_PROFORMAS)
        invoice = self._repository.get_invoice(invoice_id, user.branch)
        if invoice is None:
            raise InvoiceNotFound(invoice_id)
        if invoice.status == "void":
            return invoice
        voided = self._repository.void_invoice(invoice_id, user.branch)
        if voided is None:
            raise InvoiceNotFound(invoice_id)
        return voided


__all__ = [
    "CreateCustomer",
    "DeleteCustomer",
    "GetCustomer",
    "GetInvoice",
    "ListCustomers",
    "ListInvoices",
    "UpdateCustomer",
    "UpdateInvoice",
    "VoidInvoice",
    "CustomerHasInvoices",
]
