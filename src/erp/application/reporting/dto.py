from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True, slots=True)
class BranchOverview:
    branch: str
    customers_count: int
    posted_invoices_count: int
    active_services_count: int
    net_sales_rial: int


@dataclass(frozen=True, slots=True)
class OverdueCustomerBalance:
    customer_id: int
    customer_name: str
    branch: str
    overdue_balance_rial: int


@dataclass(frozen=True, slots=True)
class OverdueSummary:
    customers_with_overdue_debt_count: int
    outstanding_overdue_balance_rial: int


@dataclass(frozen=True, slots=True)
class TopServiceSales:
    service_id: int
    service_name: str
    net_sales_rial: int


@dataclass(frozen=True, slots=True)
class MonthlyNetSalesComparison:
    first_month: date
    second_month: date
    first_month_net_sales_rial: int
    second_month_net_sales_rial: int
    change_rial: int
    change_pct: float | None
    percentage_explanation: str | None


@dataclass(frozen=True, slots=True)
class CustomerPurchaseHistoryLine:
    invoice_date: date
    service_id: int
    service_name: str
    net_amount_rial: int


@dataclass(frozen=True, slots=True)
class NetSalesReport:
    start_date: date
    end_date: date
    branch: str
    service_id: int | None
    net_sales_rial: int


@dataclass(frozen=True, slots=True)
class TopServicesReport:
    start_date: date
    end_date: date
    branch: str
    services: tuple[TopServiceSales, ...]


@dataclass(frozen=True, slots=True)
class OverdueReport:
    reference_date: date
    branch: str
    summary: OverdueSummary
    customers: tuple[OverdueCustomerBalance, ...]


@dataclass(frozen=True, slots=True)
class ActiveCustomersReport:
    reference_date: date
    period_start: date
    branch: str
    active_customers_count: int
    def asdict(self) -> dict:
        d = {
            ""
        }
        # Customize: drop sensitive fields, transform values, etc.
        d.pop("password", None)
        d["age"] = str(d["age"])  # e.g. convert to string
        return d


@dataclass(frozen=True, slots=True)
class MonthlyNetSalesReport:
    branch: str
    comparison: MonthlyNetSalesComparison


@dataclass(frozen=True, slots=True)
class CustomerPurchaseHistoryReport:
    branch: str
    customer_name: str
    start_date: date
    end_date: date
    lines: tuple[CustomerPurchaseHistoryLine, ...]
