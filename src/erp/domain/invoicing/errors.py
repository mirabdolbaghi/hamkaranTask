from __future__ import annotations


class InvoicingError(Exception):
    """Base class for invoicing domain errors."""


class CustomerNotFound(InvoicingError):
    """The customer does not exist or is not in the caller's branch."""


class ServiceNotFound(InvoicingError):
    """The requested service does not exist."""


class ServiceInactive(InvoicingError):
    """The service exists but is no longer offered."""


class InvalidQuantity(InvoicingError):
    """Invoice quantity must be a positive integer."""


class InvalidDiscount(InvoicingError):
    """Discount percentage must be an integer between 0 and 100."""


class DiscountExceedsLimit(InvoicingError):
    """The requested discount exceeds the customer's tier allowance."""

    def __init__(self, requested_pct: int, max_pct: int) -> None:
        self.requested_pct = requested_pct
        self.max_pct = max_pct
        super().__init__(
            f"discount {requested_pct}% exceeds allowed limit of {max_pct}%"
        )


class InvalidDueDate(InvoicingError):
    """Invoice due date must not be before its issue date."""
