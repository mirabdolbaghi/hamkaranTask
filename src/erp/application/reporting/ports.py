from __future__ import annotations

from datetime import date
from typing import Protocol

from .dto import (
    BranchOverview,
    CustomerPurchaseHistoryLine,
    MonthlyNetSalesComparison,
    OverdueCustomerBalance,
    OverdueSummary,
    TopServiceSales,
)


class BranchOverviewRepository(Protocol):
    def get_overview(self, branch: str) -> BranchOverview: ...


class ReportingRepository(BranchOverviewRepository, Protocol):
    def direct_net_sales(
        self,
        start_date: date,
        end_date: date,
        branch: str | None = None,
        service_id: int | None = None,
    ) -> int: ...

    def get_overdue_customers(
        self,
        reference_date: date,
        branch: str | None = None,
    ) -> list[OverdueCustomerBalance]: ...

    def get_overdue_summary(
        self,
        reference_date: date,
        branch: str | None = None,
    ) -> OverdueSummary: ...

    def get_top_services(
        self,
        start_date: date,
        end_date: date,
        branch: str | None = None,
        limit: int = 3,
    ) -> list[TopServiceSales]: ...

    def compare_monthly_net_sales(
        self,
        first_month: date,
        second_month: date,
        branch: str | None = None,
    ) -> MonthlyNetSalesComparison: ...

    def get_customer_purchase_history(
        self,
        customer_name: str,
        start_date: date,
        end_date: date,
        branch: str | None = None,
    ) -> list[CustomerPurchaseHistoryLine]: ...

    def get_active_customers_count(
        self,
        reference_date: date,
        branch: str | None = None,
    ) -> int: ...
