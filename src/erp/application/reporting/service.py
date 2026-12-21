"""Application use cases for the branch reporting functions."""

from __future__ import annotations

from datetime import date, timedelta

from erp.application.identity.authorization import ensure_permission
from erp.domain.identity.models import Permission, User

from .dto import (
    ActiveCustomersReport,
    CustomerPurchaseHistoryReport,
    MonthlyNetSalesReport,
    NetSalesReport,
    OverdueReport,
    OverdueSummary,
    TopServicesReport,
)
from .ports import ReportingRepository

ACTIVE_CUSTOMER_WINDOW_DAYS = 90
MAX_TOP_SERVICES = 20


def _validate_range(start_date: date, end_date: date) -> None:
    if start_date > end_date:
        raise ValueError("start_date must not be after end_date")


class GetNetSalesReport:
    def __init__(self, repository: ReportingRepository) -> None:
        self._repository = repository

    def execute(
        self,
        user: User,
        start_date: date,
        end_date: date,
        *,
        service_id: int | None = None,
    ) -> NetSalesReport:
        ensure_permission(user, Permission.VIEW_REPORTS)
        _validate_range(start_date, end_date)
        total = self._repository.direct_net_sales(
            start_date, end_date, branch=user.branch, service_id=service_id
        )
        return NetSalesReport(
            start_date=start_date,
            end_date=end_date,
            branch=user.branch,
            service_id=service_id,
            net_sales_rial=total,
        )


class GetTopServicesReport:
    def __init__(self, repository: ReportingRepository) -> None:
        self._repository = repository

    def execute(
        self,
        user: User,
        start_date: date,
        end_date: date,
        *,
        limit: int = 3,
    ) -> TopServicesReport:
        ensure_permission(user, Permission.VIEW_REPORTS)
        _validate_range(start_date, end_date)
        bounded_limit = max(1, min(limit, MAX_TOP_SERVICES))
        services = self._repository.get_top_services(
            start_date, end_date, branch=user.branch, limit=bounded_limit
        )
        return TopServicesReport(
            start_date=start_date,
            end_date=end_date,
            branch=user.branch,
            services=tuple(services),
        )


class GetOverdueReport:
    def __init__(self, repository: ReportingRepository) -> None:
        self._repository = repository

    def execute(self, user: User, reference_date: date) -> OverdueReport:
        ensure_permission(user, Permission.VIEW_REPORTS)
        customers = tuple(
            self._repository.get_overdue_customers(
                reference_date, branch=user.branch
            )
        )
        summary = OverdueSummary(
            customers_with_overdue_debt_count=len(customers),
            outstanding_overdue_balance_rial=sum(
                customer.overdue_balance_rial for customer in customers
            ),
        )
        return OverdueReport(
            reference_date=reference_date,
            branch=user.branch,
            summary=summary,
            customers=customers,
        )


class GetActiveCustomersReport:
    def __init__(self, repository: ReportingRepository) -> None:
        self._repository = repository

    def execute(self, user: User, reference_date: date) -> ActiveCustomersReport:
        ensure_permission(user, Permission.VIEW_REPORTS)
        start_date = reference_date - timedelta(
            days=ACTIVE_CUSTOMER_WINDOW_DAYS - 1
        )
        count = self._repository.get_active_customers_count(
            reference_date, branch=user.branch
        )
        return ActiveCustomersReport(
            reference_date=reference_date,
            period_start=start_date,
            branch=user.branch,
            active_customers_count=count,
        )


class CompareMonthlyNetSalesReport:
    def __init__(self, repository: ReportingRepository) -> None:
        self._repository = repository

    def execute(
        self,
        user: User,
        first_month: date,
        second_month: date,
    ) -> MonthlyNetSalesReport:
        ensure_permission(user, Permission.VIEW_REPORTS)
        comparison = self._repository.compare_monthly_net_sales(
            first_month, second_month, branch=user.branch
        )
        return MonthlyNetSalesReport(
            branch=user.branch,
            comparison=comparison,
        )


class GetCustomerPurchaseHistoryReport:
    def __init__(self, repository: ReportingRepository) -> None:
        self._repository = repository

    def execute(
        self,
        user: User,
        customer_name: str,
        start_date: date,
        end_date: date,
    ) -> CustomerPurchaseHistoryReport:
        ensure_permission(user, Permission.VIEW_REPORTS)
        cleaned = customer_name.strip()
        if not cleaned:
            raise ValueError("customer_name must not be empty")
        _validate_range(start_date, end_date)
        lines = self._repository.get_customer_purchase_history(
            cleaned, start_date, end_date, branch=user.branch
        )
        return CustomerPurchaseHistoryReport(
            branch=user.branch,
            customer_name=cleaned,
            start_date=start_date,
            end_date=end_date,
            lines=tuple(lines),
        )
