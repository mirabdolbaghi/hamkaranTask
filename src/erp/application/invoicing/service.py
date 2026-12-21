from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta

from erp.application.identity.authorization import ensure_permission
from erp.domain.identity.models import Permission, User
from erp.domain.invoicing.errors import (
    CustomerNotFound,
    DiscountExceedsLimit,
    InvalidDiscount,
    InvalidDueDate,
    InvalidQuantity,
    ServiceInactive,
    ServiceNotFound,
)
from erp.domain.invoicing.models import (
    Customer,
    Service,
    calculate_net_amount_rial,
)

from .dto import CreatedInvoice, CreateInvoiceCommand
from .ports import InvoiceRepository

DEFAULT_PAYMENT_TERM_DAYS = 30


class CreateInvoice:
    """Create a posted invoice for one customer, service and quantity.

    The caller's branch is always taken from the authenticated user, never from
    the request. The unit price is the service's current list price, and the
    discount is capped according to the customer's tier.
    """

    def __init__(
        self,
        repository: InvoiceRepository,
        *,
        clock: Callable[[], date] = date.today,
        payment_term_days: int = DEFAULT_PAYMENT_TERM_DAYS,
    ) -> None:
        self._repository = repository
        self._clock = clock
        self._payment_term_days = payment_term_days

    def execute(self, user: User, command: CreateInvoiceCommand) -> CreatedInvoice:
        ensure_permission(user, Permission.MANAGE_PROFORMAS)

        if command.quantity <= 0:
            raise InvalidQuantity("quantity must be a positive integer")
        if command.discount_pct < 0 or command.discount_pct > 100:
            raise InvalidDiscount("discount_pct must be between 0 and 100")

        customer = self._resolve_customer(user, command)
        service = self._resolve_service(command)

        max_discount = customer.max_discount_pct()
        if command.discount_pct > max_discount:
            raise DiscountExceedsLimit(command.discount_pct, max_discount)

        issued = self._clock()
        due = command.due_date or issued + timedelta(days=self._payment_term_days)
        if due < issued:
            raise InvalidDueDate(issued, due)

        total_rial = calculate_net_amount_rial(
            command.quantity,
            service.price_rial,
            command.discount_pct,
        )
        return self._repository.create_invoice(
            customer=customer,
            service=service,
            quantity=command.quantity,
            discount_pct=command.discount_pct,
            issued=issued,
            due=due,
            total_rial=total_rial,
        )

    def _resolve_customer(
        self, user: User, command: CreateInvoiceCommand
    ) -> Customer:
        customer_name = (
            command.customer_name.strip() if command.customer_name else None
        )
        if command.customer_id is not None:
            customer = self._repository.get_customer(command.customer_id)
            if customer is None:
                raise CustomerNotFound(command.customer_id)
            if customer_name is not None and customer.name != customer_name:
                raise CustomerNotFound(command.customer_id)
        elif customer_name:
            customer = self._repository.get_customer_by_name(customer_name)
            if customer is None:
                raise CustomerNotFound(customer_name)
        else:
            raise CustomerNotFound("customer_id or customer_name is required")

        if not user.can_access_branch(customer.branch):
            raise CustomerNotFound(customer.id)
        return customer

    def _resolve_service(self, command: CreateInvoiceCommand) -> Service:
        service_name = command.service_name.strip() if command.service_name else None
        if command.service_id is not None:
            service = self._repository.get_service(command.service_id)
            if service is None:
                raise ServiceNotFound(command.service_id)
            if service_name is not None and service.name != service_name:
                raise ServiceNotFound(command.service_id)
        elif service_name:
            service = self._repository.get_service_by_name(service_name)
            if service is None:
                raise ServiceNotFound(service_name)
        else:
            raise ServiceNotFound("service_id or service_name is required")

        if not service.active:
            raise ServiceInactive(service.id)
        return service
