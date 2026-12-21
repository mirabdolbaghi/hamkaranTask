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


class InvalidCustomerName(InvoicingError):
    """Customer name must be a non-empty string."""


class InvalidCustomerTier(InvoicingError):
    """Customer tier must be one of the supported customer levels."""


class CustomerAlreadyExists(InvoicingError):
    """A customer with the same name already exists in the branch."""


class CustomerHasInvoices(InvoicingError):
    """A customer with invoices cannot be deleted."""


class InvoiceNotFound(InvoicingError):
    """The invoice does not exist or is not in the caller's branch."""


class InvoiceNotEditable(InvoicingError):
    """Only posted invoices can be updated."""


class InvalidInvoiceLine(InvoicingError):
    """The invoice update does not identify a valid line to change."""
