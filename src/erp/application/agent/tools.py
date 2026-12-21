"""Tools exposed to the LLM agent.

Every tool receives the authenticated user and only queries or mutates data in
that user's branch. Tool failures are returned to the model as structured JSON
so it can explain the error without crashing the agent loop.
"""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Callable
from dataclasses import asdict, is_dataclass
from datetime import date, datetime, timedelta
from typing import Any

from erp.application.agent.dto import ToolDefinition, ToolExecution
from erp.application.invoicing.crud import (
    CreateCustomer,
    DeleteCustomer,
    GetCustomer,
    GetInvoice,
    ListCustomers,
    ListInvoices,
    UpdateCustomer,
    UpdateInvoice,
    VoidInvoice,
)
from erp.application.invoicing.dto import (
    CreateCustomerCommand,
    CreateInvoiceCommand,
    UpdateCustomerCommand,
    UpdateInvoiceCommand,
)
from erp.application.invoicing.ports import InvoicingRepository
from erp.application.invoicing.service import CreateInvoice
from erp.application.knowledge.dto import KnowledgeSearchHit
from erp.application.knowledge.service import AskKnowledgeBase
from erp.application.reporting.dto import BranchOverview
from erp.application.reporting.ports import ReportingRepository
from erp.application.reporting.service import (
    CompareMonthlyNetSalesReport,
    GetActiveCustomersReport,
    GetCustomerPurchaseHistoryReport,
    GetNetSalesReport,
    GetOverdueReport,
    GetTopServicesReport,
)
from erp.domain.identity.errors import PermissionDenied
from erp.domain.identity.models import User
from erp.domain.invoicing import errors as invoicing_errors

logger = logging.getLogger("erp.agent.tools")

_DIGITS = str.maketrans(
    "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩",
    "01234567890123456789",
)
_ISO_DATE = re.compile(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$")
_ISO_MONTH = re.compile(r"^(\d{4})[-/](\d{1,2})$")
_MAX_LOG_PAYLOAD_CHARS = 2000


def _log_payload(value: Any, *, limit: int = _MAX_LOG_PAYLOAD_CHARS) -> str:
    """Serialize a tool argument or result for logging, bounded in size."""
    try:
        rendered = json.dumps(_to_jsonable(value), ensure_ascii=False)
    except (TypeError, ValueError):
        rendered = repr(value)
    if len(rendered) > limit:
        return f"{rendered[:limit]}…(truncated)"
    return rendered


def _to_jsonable(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        return _to_jsonable(asdict(value))
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): _to_jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_to_jsonable(item) for item in value]
    return value


def parse_date_argument(value: Any, *, field_name: str) -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be an ISO date string")
    cleaned = value.strip().translate(_DIGITS).replace("/", "-")
    match = _ISO_DATE.match(cleaned)
    if match is None:
        raise ValueError(f"{field_name} must use YYYY-MM-DD format")
    year, month, day = (int(part) for part in match.groups())
    return date(year, month, day)


def parse_month_argument(value: Any, *, field_name: str) -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value.replace(day=1)
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must use YYYY-MM or YYYY-MM-DD format")
    cleaned = value.strip().translate(_DIGITS).replace("/", "-")
    month_match = _ISO_MONTH.match(cleaned)
    if month_match is not None:
        year, month = (int(part) for part in month_match.groups())
        return date(year, month, 1)
    full = parse_date_argument(cleaned, field_name=field_name)
    return full.replace(day=1)


def _month_end(value: date) -> date:
    start = value.replace(day=1)
    if start.month == 12:
        next_month = date(start.year + 1, 1, 1)
    else:
        next_month = date(start.year, start.month + 1, 1)
    return next_month - timedelta(days=1)


def _require_str(args: dict[str, Any], name: str) -> str:
    value = args.get(name)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} is required and must be a non-empty string")
    return value.strip()


def _optional_str(args: dict[str, Any], name: str) -> str | None:
    value = args.get(name)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"{name} must be a string")
    cleaned = value.strip()
    return cleaned or None


def _require_int(args: dict[str, Any], name: str) -> int:
    value = args.get(name)
    return _coerce_int(value, name)


def _optional_int(args: dict[str, Any], name: str) -> int | None:
    value = args.get(name)
    if value is None:
        return None
    return _coerce_int(value, name)


def _coerce_int(value: Any, name: str) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be an integer")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        cleaned = value.strip().translate(_DIGITS)
        if cleaned and (cleaned.isdigit() or (
            cleaned[0] in "+-" and cleaned[1:].isdigit()
        )):
            return int(cleaned)
    if isinstance(value, float) and value.is_integer():
        return int(value)
    raise ValueError(f"{name} must be an integer")


def _optional_date(
    args: dict[str, Any], name: str, *, default: date | None = None
) -> date:
    value = args.get(name)
    if value is None:
        if default is None:
            raise ValueError(f"{name} is required")
        return default
    return parse_date_argument(value, field_name=name)


def _format_tool_error(exc: Exception) -> str:
    if isinstance(exc, PermissionDenied):
        return "permission denied for this operation"
    if isinstance(exc, invoicing_errors.CustomerNotFound):
        return "customer not found in your branch"
    if isinstance(exc, invoicing_errors.CustomerAlreadyExists):
        return "a customer with this name already exists in your branch"
    if isinstance(exc, invoicing_errors.CustomerHasInvoices):
        return "customer has invoices and cannot be deleted"
    if isinstance(exc, invoicing_errors.ServiceNotFound):
        return "service not found"
    if isinstance(exc, invoicing_errors.ServiceInactive):
        return "service is inactive"
    if isinstance(exc, invoicing_errors.DiscountExceedsLimit):
        return (
            f"discount exceeds allowed limit of {exc.max_pct} percent "
            "for this customer tier"
        )
    if isinstance(exc, invoicing_errors.InvalidQuantity):
        return "quantity must be a positive integer"
    if isinstance(exc, invoicing_errors.InvalidDiscount):
        return "discount_pct must be between 0 and 100"
    if isinstance(exc, invoicing_errors.InvalidDueDate):
        return "due_date must not be before the invoice issue date"
    if isinstance(exc, invoicing_errors.InvoiceNotFound):
        return "invoice not found in your branch"
    if isinstance(exc, invoicing_errors.InvoiceNotEditable):
        return "only posted invoices can be edited"
    if isinstance(exc, invoicing_errors.InvalidCustomerName):
        return "customer name must not be empty"
    if isinstance(exc, invoicing_errors.InvalidCustomerTier):
        return "customer tier must be gold or standard"
    return str(exc) or exc.__class__.__name__


def _tool(
    name: str,
    description: str,
    properties: dict[str, Any],
    required: list[str] | None = None,
) -> ToolDefinition:
    return ToolDefinition(
        name=name,
        description=description,
        parameters={
            "type": "object",
            "properties": properties,
            "required": required or [],
        },
    )


_DATE_PROP = {"type": "string", "description": "Date in YYYY-MM-DD format"}
_MONTH_PROP = {
    "type": "string",
    "description": "Calendar month in YYYY-MM or YYYY-MM-DD format",
}


def build_tool_definitions() -> list[ToolDefinition]:
    """Return the JSON-schema tool catalog sent to the LLM."""
    return [
        _tool(
            "search_knowledge_base",
            "Search the organization's policy and reporting"
            "knowledge base. Use this for policy reporting rules, discount limits, "
            "definitions of reports, and operating procedures. Always cite "
            "the returned document ids.",
            {
                "question": {"type": "string", "description": "Search question"},
                "top_k": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 10,
                    "description": "Number of documents to retrieve",
                },
            },
            ["question"],
        ),
        _tool(
            "get_branch_overview",
            "Get the dashboard overview for the authenticated user's branch.",
            {},
        ),
        _tool(
            "get_net_sales",
            "Calculate net sales in Rial for an inclusive date range in the "
            "user's branch, optionally filtered by service_id.",
            {
                "start_date": _DATE_PROP,
                "end_date": _DATE_PROP,
                "service_id": {"type": "integer"},
            },
            ["start_date", "end_date"],
        ),
        _tool(
            "get_top_services",
            "Get the top services by net sales (Rial) for an inclusive date "
            "range in the user's branch. Ties are broken by smaller service id.",
            {
                "start_date": _DATE_PROP,
                "end_date": _DATE_PROP,
                "limit": {"type": "integer", "minimum": 1, "maximum": 20},
            },
            ["start_date", "end_date"],
        ),
        _tool(
            "get_overdue_report",
            "List customers with positive overdue balances and the overdue "
            "summary as of a reference date in the user's branch.",
            {"reference_date": _DATE_PROP},
            ["reference_date"],
        ),
        _tool(
            "get_active_customers",
            "Count active customers in the user's branch as of a reference "
            "date using the 90-day posted-invoice definition.",
            {"reference_date": _DATE_PROP},
            ["reference_date"],
        ),
        _tool(
            "compare_monthly_net_sales",
            "Compare net sales between two calendar months in the user's branch.",
            {"first_month": _MONTH_PROP, "second_month": _MONTH_PROP},
            ["first_month", "second_month"],
        ),
        _tool(
            "get_customer_purchase_history",
            "Get posted invoice line items for one customer in an inclusive "
            "date range in the user's branch.",
            {
                "customer_name": {"type": "string"},
                "start_date": _DATE_PROP,
                "end_date": _DATE_PROP,
            },
            ["customer_name", "start_date", "end_date"],
        ),
        _tool(
            "list_customers",
            "List customers in the user's branch, optionally filtered by name.",
            {
                "search": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200},
            },
        ),
        _tool(
            "get_customer",
            "Get a single customer by id from the user's branch.",
            {"customer_id": {"type": "integer", "minimum": 1}},
            ["customer_id"],
        ),
        _tool(
            "create_customer",
            "Create a customer in the authenticated user's branch.",
            {
                "name": {"type": "string"},
                "tier": {"type": "string", "enum": ["gold", "standard"]},
            },
            ["name"],
        ),
        _tool(
            "update_customer",
            "Update a customer's name or tier in the user's branch.",
            {
                "customer_id": {"type": "integer", "minimum": 1},
                "name": {"type": "string"},
                "tier": {"type": "string", "enum": ["gold", "standard"]},
            },
            ["customer_id"],
        ),
        _tool(
            "delete_customer",
            "Delete a customer from the user's branch. Fails when the customer "
            "has invoices.",
            {"customer_id": {"type": "integer", "minimum": 1}},
            ["customer_id"],
        ),
        _tool(
            "list_invoices",
            "List invoices in the user's branch with optional customer/status "
            "filters. Returns most recent invoices first.",
            {
                "customer_id": {"type": "integer", "minimum": 1},
                "customer_name": {"type": "string"},
                "status": {"type": "string", "enum": ["posted", "void"]},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100},
            },
        ),
        _tool(
            "get_invoice",
            "Get an invoice with its line items by id from the user's branch.",
            {"invoice_id": {"type": "integer", "minimum": 1}},
            ["invoice_id"],
        ),
        _tool(
            "create_invoice",
            "Create a posted invoice for a customer and active service with a "
            "positive integer quantity, current list price, optional discount "
            "and optional due date. Identify customer and service by id or "
            "exact name.",
            {
                "customer_id": {"type": "integer", "minimum": 1},
                "customer_name": {"type": "string"},
                "service_id": {"type": "integer", "minimum": 1},
                "service_name": {"type": "string"},
                "quantity": {"type": "integer", "minimum": 1},
                "discount_pct": {"type": "integer", "minimum": 0, "maximum": 100},
                "due_date": _DATE_PROP,
            },
            ["quantity"],
        ),
        _tool(
            "update_invoice",
            "Update a posted invoice in the user's branch. The invoice line is "
            "replaced with the selected service, quantity and discount.",
            {
                "invoice_id": {"type": "integer", "minimum": 1},
                "customer_id": {"type": "integer", "minimum": 1},
                "customer_name": {"type": "string"},
                "service_id": {"type": "integer", "minimum": 1},
                "service_name": {"type": "string"},
                "quantity": {"type": "integer", "minimum": 1},
                "discount_pct": {"type": "integer", "minimum": 0, "maximum": 100},
                "due_date": _DATE_PROP,
            },
            ["invoice_id"],
        ),
        _tool(
            "delete_invoice",
            "Void (cancel) an invoice in the user's branch without deleting "
            "its history.",
            {"invoice_id": {"type": "integer", "minimum": 1}},
            ["invoice_id"],
        ),
    ]


class AssistantToolkit:
    """Execute LLM tool calls against the application use cases."""

    def __init__(
        self,
        user: User,
        *,
        ask_knowledge: AskKnowledgeBase,
        reporting_repository: ReportingRepository,
        invoicing_repository: InvoicingRepository,
        clock: Callable[[], date] = date.today,
    ) -> None:
        self._user = user
        self._ask_knowledge = ask_knowledge
        self._reporting = reporting_repository
        self._invoicing = invoicing_repository
        self._clock = clock

        self._net_sales = GetNetSalesReport(reporting_repository)
        self._top_services = GetTopServicesReport(reporting_repository)
        self._overdue = GetOverdueReport(reporting_repository)
        self._active_customers = GetActiveCustomersReport(reporting_repository)
        self._monthly_comparison = CompareMonthlyNetSalesReport(reporting_repository)
        self._purchase_history = GetCustomerPurchaseHistoryReport(
            reporting_repository
        )

        self._list_customers = ListCustomers(invoicing_repository)
        self._get_customer = GetCustomer(invoicing_repository)
        self._create_customer = CreateCustomer(invoicing_repository)
        self._update_customer = UpdateCustomer(invoicing_repository)
        self._delete_customer = DeleteCustomer(invoicing_repository)
        self._create_invoice = CreateInvoice(invoicing_repository, clock=clock)
        self._list_invoices = ListInvoices(invoicing_repository)
        self._get_invoice = GetInvoice(invoicing_repository)
        self._update_invoice = UpdateInvoice(
            invoicing_repository, invoicing_repository
        )
        self._delete_invoice = VoidInvoice(invoicing_repository)

    def definitions(self) -> list[ToolDefinition]:
        return build_tool_definitions()

    def execute(self, name: str, arguments: dict[str, Any]) -> ToolExecution:
        handlers: dict[str, Callable[[dict[str, Any]], tuple[Any, tuple[KnowledgeSearchHit, ...]]]] = {
            "search_knowledge_base": self._search_knowledge,
            "get_branch_overview": self._get_branch_overview,
            "get_net_sales": self._get_net_sales,
            "get_top_services": self._get_top_services,
            "get_overdue_report": self._get_overdue_report,
            "get_active_customers": self._get_active_customers,
            "compare_monthly_net_sales": self._compare_monthly_net_sales,
            "get_customer_purchase_history": self._get_customer_purchase_history,
            "list_customers": self._list_customers_tool,
            "get_customer": self._get_customer_tool,
            "create_customer": self._create_customer_tool,
            "update_customer": self._update_customer_tool,
            "delete_customer": self._delete_customer_tool,
            "list_invoices": self._list_invoices_tool,
            "get_invoice": self._get_invoice_tool,
            "create_invoice": self._create_invoice_tool,
            "update_invoice": self._update_invoice_tool,
            "delete_invoice": self._delete_invoice_tool,
        }
        started_at = time.perf_counter()
        logger.info(
            "agent tool call started tool=%s user_id=%s username=%s "
            "branch=%s arguments=%s",
            name,
            self._user.id,
            self._user.username,
            self._user.branch,
            _log_payload(arguments),
        )
        handler = handlers.get(name)
        if handler is None:
            duration_ms = (time.perf_counter() - started_at) * 1000
            error = f"unknown tool: {name}"
            logger.warning(
                "agent tool call failed tool=%s user_id=%s username=%s "
                "branch=%s duration_ms=%.1f error=%s arguments=%s",
                name,
                self._user.id,
                self._user.username,
                self._user.branch,
                duration_ms,
                error,
                _log_payload(arguments),
            )
            payload = {"ok": False, "error": error}
            return ToolExecution(
                name=name,
                arguments=arguments,
                ok=False,
                content=json.dumps(payload, ensure_ascii=False),
                data=payload,
            )
        try:
            data, sources = handler(arguments)
        except Exception as exc:  # Tool errors are reported back to the model.
            duration_ms = (time.perf_counter() - started_at) * 1000
            message = _format_tool_error(exc)
            logger.warning(
                "agent tool call failed tool=%s user_id=%s username=%s "
                "branch=%s duration_ms=%.1f error=%s exception=%s arguments=%s",
                name,
                self._user.id,
                self._user.username,
                self._user.branch,
                duration_ms,
                message,
                exc.__class__.__name__,
                _log_payload(arguments),
            )
            payload = {"ok": False, "error": message}
            return ToolExecution(
                name=name,
                arguments=arguments,
                ok=False,
                content=json.dumps(payload, ensure_ascii=False),
                data=payload,
            )
        duration_ms = (time.perf_counter() - started_at) * 1000
        jsonable = _to_jsonable(data)
        logger.info(
            "agent tool call succeeded tool=%s user_id=%s username=%s "
            "branch=%s duration_ms=%.1f result=%s",
            name,
            self._user.id,
            self._user.username,
            self._user.branch,
            duration_ms,
            _log_payload(jsonable),
        )
        payload = {"ok": True, "data": jsonable}
        return ToolExecution(
            name=name,
            arguments=arguments,
            ok=True,
            content=json.dumps(payload, ensure_ascii=False),
            data=jsonable,
            sources=sources,
        )

    # ------------------------------------------------------------------
    # Knowledge
    # ------------------------------------------------------------------
    def _search_knowledge(
        self, args: dict[str, Any]
    ) -> tuple[Any, tuple[KnowledgeSearchHit, ...]]:
        question = _require_str(args, "question")
        top_k = _optional_int(args, "top_k") or 3
        answer = self._ask_knowledge.execute(
            self._user, question, top_k=top_k
        )
        data = {
            "question": answer.question,
            "answer": answer.answer,
            "sources": [
                {
                    "document_id": hit.document_id,
                    "title": hit.title,
                    "valid_from": hit.valid_from,
                    "body": hit.body,
                    "score": hit.score,
                }
                for hit in answer.sources
            ],
        }
        return data, answer.sources

    # ------------------------------------------------------------------
    # Reporting
    # ------------------------------------------------------------------
    def _get_branch_overview(
        self, args: dict[str, Any]
    ) -> tuple[BranchOverview, tuple[KnowledgeSearchHit, ...]]:
        del args
        return self._reporting.get_overview(self._user.branch), ()

    def _get_net_sales(self, args: dict[str, Any]) -> tuple[Any, tuple[KnowledgeSearchHit, ...]]:
        report = self._net_sales.execute(
            self._user,
            _optional_date(args, "start_date"),
            _optional_date(args, "end_date"),
            service_id=_optional_int(args, "service_id"),
        )
        return report, ()

    def _get_top_services(self, args: dict[str, Any]) -> tuple[Any, tuple[KnowledgeSearchHit, ...]]:
        report = self._top_services.execute(
            self._user,
            _optional_date(args, "start_date"),
            _optional_date(args, "end_date"),
            limit=_optional_int(args, "limit") or 3,
        )
        return report, ()

    def _get_overdue_report(self, args: dict[str, Any]) -> tuple[Any, tuple[KnowledgeSearchHit, ...]]:
        report = self._overdue.execute(
            self._user, _optional_date(args, "reference_date")
        )
        return report, ()

    def _get_active_customers(self, args: dict[str, Any]) -> tuple[Any, tuple[KnowledgeSearchHit, ...]]:
        report = self._active_customers.execute(
            self._user, _optional_date(args, "reference_date")
        )
        return report, ()

    def _compare_monthly_net_sales(self, args: dict[str, Any]) -> tuple[Any, tuple[KnowledgeSearchHit, ...]]:
        first = parse_month_argument(
            args.get("first_month"), field_name="first_month"
        )
        second = parse_month_argument(
            args.get("second_month"), field_name="second_month"
        )
        report = self._monthly_comparison.execute(self._user, first, second)
        return report, ()

    def _get_customer_purchase_history(self, args: dict[str, Any]) -> tuple[Any, tuple[KnowledgeSearchHit, ...]]:
        report = self._purchase_history.execute(
            self._user,
            _require_str(args, "customer_name"),
            _optional_date(args, "start_date"),
            _optional_date(args, "end_date"),
        )
        return report, ()

    # ------------------------------------------------------------------
    # Customer CRUD
    # ------------------------------------------------------------------
    def _list_customers_tool(self, args: dict[str, Any]) -> tuple[Any, tuple[KnowledgeSearchHit, ...]]:
        customers = self._list_customers.execute(
            self._user, search=_optional_str(args, "search")
        )
        limit = _optional_int(args, "limit") or 50
        limit = max(1, min(limit, 200))
        return {
            "customers": customers[:limit],
            "count": len(customers[:limit]),
            "total_count": len(customers),
            "truncated": len(customers) > limit,
        }, ()

    def _get_customer_tool(self, args: dict[str, Any]) -> tuple[Any, tuple[KnowledgeSearchHit, ...]]:
        return self._get_customer.execute(
            self._user, _require_int(args, "customer_id")
        ), ()

    def _create_customer_tool(self, args: dict[str, Any]) -> tuple[Any, tuple[KnowledgeSearchHit, ...]]:
        customer = self._create_customer.execute(
            self._user,
            CreateCustomerCommand(
                name=_require_str(args, "name"),
                tier=_optional_str(args, "tier") or "standard",
            ),
        )
        return customer, ()

    def _update_customer_tool(self, args: dict[str, Any]) -> tuple[Any, tuple[KnowledgeSearchHit, ...]]:
        customer = self._update_customer.execute(
            self._user,
            UpdateCustomerCommand(
                customer_id=_require_int(args, "customer_id"),
                name=_optional_str(args, "name"),
                tier=_optional_str(args, "tier"),
            ),
        )
        return customer, ()

    def _delete_customer_tool(self, args: dict[str, Any]) -> tuple[Any, tuple[KnowledgeSearchHit, ...]]:
        customer_id = _require_int(args, "customer_id")
        self._delete_customer.execute(self._user, customer_id)
        return {"deleted": True, "customer_id": customer_id}, ()

    # ------------------------------------------------------------------
    # Invoice CRUD
    # ------------------------------------------------------------------
    def _list_invoices_tool(self, args: dict[str, Any]) -> tuple[Any, tuple[KnowledgeSearchHit, ...]]:
        invoices = self._list_invoices.execute(
            self._user,
            customer_id=_optional_int(args, "customer_id"),
            customer_name=_optional_str(args, "customer_name"),
            status=_optional_str(args, "status"),
        )
        limit = _optional_int(args, "limit") or 50
        limit = max(1, min(limit, 100))
        return {
            "invoices": invoices[:limit],
            "count": len(invoices[:limit]),
            "total_count": len(invoices),
            "truncated": len(invoices) > limit,
        }, ()

    def _get_invoice_tool(self, args: dict[str, Any]) -> tuple[Any, tuple[KnowledgeSearchHit, ...]]:
        return self._get_invoice.execute(
            self._user, _require_int(args, "invoice_id")
        ), ()

    def _create_invoice_tool(self, args: dict[str, Any]) -> tuple[Any, tuple[KnowledgeSearchHit, ...]]:
        due_date = args.get("due_date")
        invoice = self._create_invoice.execute(
            self._user,
            CreateInvoiceCommand(
                customer_id=_optional_int(args, "customer_id"),
                customer_name=_optional_str(args, "customer_name"),
                service_id=_optional_int(args, "service_id"),
                service_name=_optional_str(args, "service_name"),
                quantity=_require_int(args, "quantity"),
                discount_pct=_optional_int(args, "discount_pct") or 0,
                due_date=(
                    parse_date_argument(due_date, field_name="due_date")
                    if due_date is not None
                    else None
                ),
            ),
        )
        return invoice, ()

    def _update_invoice_tool(self, args: dict[str, Any]) -> tuple[Any, tuple[KnowledgeSearchHit, ...]]:
        due_date = args.get("due_date")
        invoice = self._update_invoice.execute(
            self._user,
            UpdateInvoiceCommand(
                invoice_id=_require_int(args, "invoice_id"),
                customer_id=_optional_int(args, "customer_id"),
                customer_name=_optional_str(args, "customer_name"),
                service_id=_optional_int(args, "service_id"),
                service_name=_optional_str(args, "service_name"),
                quantity=_optional_int(args, "quantity"),
                discount_pct=_optional_int(args, "discount_pct"),
                due_date=(
                    parse_date_argument(due_date, field_name="due_date")
                    if due_date is not None
                    else None
                ),
            ),
        )
        return invoice, ()

    def _delete_invoice_tool(self, args: dict[str, Any]) -> tuple[Any, tuple[KnowledgeSearchHit, ...]]:
        return self._delete_invoice.execute(
            self._user, _require_int(args, "invoice_id")
        ), ()
