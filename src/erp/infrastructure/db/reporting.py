from __future__ import annotations

import psycopg
from psycopg.rows import dict_row
from datetime import date, timedelta

from erp.application.reporting.dto import (
    BranchOverview,
    CustomerPurchaseHistoryLine,
    MonthlyNetSalesComparison,
    OverdueCustomerBalance,
    OverdueSummary,
    TopServiceSales,
)


def _month_bounds(value: date) -> tuple[date, date]:
    start = value.replace(day=1)
    if start.month == 12:
        next_start = date(start.year + 1, 1, 1)
    else:
        next_start = date(start.year, start.month + 1, 1)
    return start, next_start - timedelta(days=1)






class PostgresReportingRepository:
    def __init__(
        self,
        conn: psycopg.Connection,
        default_branch: str | None = None,
    ) -> None:
        self._conn = conn
        self._default_branch = default_branch

    def _resolve_branch(self, branch: str | None) -> str | None:
        if branch is None:
            return self._default_branch
        return branch

    def get_overview(self, branch: str | None = None) -> BranchOverview:
        branch = self._resolve_branch(branch)
        query = """
        SELECT
            %(branch)s::text AS branch,
            (
                SELECT count(*) FROM source.customers c WHERE c.branch = %(branch)s
            )::bigint AS customers_count,
            (
                SELECT count(*)
                FROM source.invoices i
                JOIN source.customers c ON c.id = i.customer_id
                WHERE c.branch = %(branch)s AND i.status = 'posted'
            )::bigint AS posted_invoices_count,
            (
                SELECT count(*) FROM source.services s WHERE s.active
            )::bigint AS active_services_count,
            COALESCE((
                SELECT sum(l.qty * l.unit_rial * (100 - l.discount_pct) / 100)
                FROM source.invoices i
                JOIN source.customers c ON c.id = i.customer_id
                JOIN source.lines l ON l.invoice_id = i.id
                WHERE c.branch = %(branch)s AND i.status = 'posted'
            ), 0)::bigint AS net_sales_rial
        """
        with self._conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, {"branch": branch})
            row = cur.fetchone()
        assert row is not None
        return BranchOverview(
            branch=row["branch"],
            customers_count=row["customers_count"],
            posted_invoices_count=row["posted_invoices_count"],
            active_services_count=row["active_services_count"],
            net_sales_rial=row["net_sales_rial"],
        )
    def direct_net_sales(
        self,
        start_date: date,
        end_date: date,
        branch: str | None = None,
        service_id: int | None = None,
    ) -> int:
        branch = self._resolve_branch(branch)
        with self._conn.cursor(row_factory=dict_row) as cur:
            row = cur.execute(
                """
                SELECT COALESCE(
                    sum(l.qty * l.unit_rial * (100 - l.discount_pct) / 100),
                    0
                )::bigint AS total
                FROM source.invoices i
                JOIN source.customers c ON c.id = i.customer_id
                JOIN source.lines l ON l.invoice_id = i.id
                WHERE i.status = 'posted'
                AND i.issued >= %(start_date)s
                AND i.issued <= %(end_date)s
                AND (%(service_id)s::int IS NULL OR l.service_id = %(service_id)s::int)
                AND (%(branch)s::text IS NULL OR c.branch = %(branch)s::text)
                """,
                {
                    "start_date": start_date,
                    "end_date": end_date,
                    "service_id": service_id,
                    "branch": branch,
                },
            ).fetchone()
            assert row is not None
            return row["total"]

    def get_overdue_customers(
        self,
        reference_date: date,
        branch: str | None = None,
    ) -> list[OverdueCustomerBalance]:
        """Return customers with positive overdue debt as of the reference date."""
        branch = self._resolve_branch(branch)
        overdue_customer_query = """
            WITH invoice_totals AS (
                SELECT
                    i.id,
                    i.customer_id,
                    sum(l.qty * l.unit_rial * (100 - l.discount_pct) / 100)::bigint AS total
                FROM source.invoices i
                JOIN source.customers c ON c.id = i.customer_id
                JOIN source.lines l ON l.invoice_id = i.id
                WHERE i.status = 'posted'
                AND i.due < %(reference_date)s
                AND c.branch = %(branch)s
                GROUP BY i.id, i.customer_id
            ),
            invoice_payments AS (
                SELECT
                    p.invoice_id,
                    sum(p.amount_rial)::bigint AS paid
                FROM source.payments p
                WHERE p.paid_on <= %(reference_date)s
                GROUP BY p.invoice_id
            ),
            customer_overdue AS (
                SELECT
                    it.customer_id,
                    sum(it.total - COALESCE(ip.paid, 0))::bigint AS overdue_balance_rial
                FROM invoice_totals it
                LEFT JOIN invoice_payments ip ON ip.invoice_id = it.id
                WHERE it.total - COALESCE(ip.paid, 0) > 0
                GROUP BY it.customer_id
            )
            SELECT
                c.id AS customer_id,
                c.name AS customer_name,
                c.branch,
                co.overdue_balance_rial
            FROM customer_overdue co
            JOIN source.customers c ON c.id = co.customer_id
            ORDER BY co.overdue_balance_rial DESC, c.id
            """
        with self._conn.cursor(row_factory=dict_row) as cur:
            rows = cur.execute(
                overdue_customer_query,
                {"reference_date": reference_date, "branch": branch},
            ).fetchall()
        return [
            OverdueCustomerBalance(
                customer_id=row["customer_id"],
                customer_name=row["customer_name"],
                branch=row["branch"],
                overdue_balance_rial=row["overdue_balance_rial"],
            )
            for row in rows
        ]

    def get_overdue_summary(
        self,
        reference_date: date,
        branch: str | None = None,
    ) -> OverdueSummary:
        """Return overdue customer count and total outstanding overdue balance."""
        overdue_customers = self.get_overdue_customers(reference_date, branch)
        return OverdueSummary(
            customers_with_overdue_debt_count=len(overdue_customers),
            outstanding_overdue_balance_rial=sum(
                customer.overdue_balance_rial for customer in overdue_customers
            ),
        )

    def get_top_services(
        self,
        start_date: date,
        end_date: date,
        branch: str | None = None,
        limit: int = 3,
    ) -> list[TopServiceSales]:
        """Return top services by net sales for the period, scoped by branch."""
        branch = self._resolve_branch(branch)
        if limit <= 0:
            return []
        query = """
            SELECT
                s.id AS service_id,
                s.name AS service_name,
                sum(
                    l.qty * l.unit_rial * (100 - l.discount_pct) / 100
                )::bigint AS net_sales_rial
            FROM source.invoices i
            JOIN source.customers c ON c.id = i.customer_id
            JOIN source.lines l ON l.invoice_id = i.id
            JOIN source.services s ON s.id = l.service_id
            WHERE i.status = 'posted'
              AND i.issued >= %(start_date)s
              AND i.issued <= %(end_date)s
              AND c.branch = %(branch)s
            GROUP BY s.id, s.name
            ORDER BY net_sales_rial DESC, s.id ASC
            LIMIT %(limit)s
        """
        with self._conn.cursor(row_factory=dict_row) as cur:
            rows = cur.execute(
                query,
                {
                    "start_date": start_date,
                    "end_date": end_date,
                    "branch": branch,
                    "limit": limit,
                },
            ).fetchall()
        return [
            TopServiceSales(
                service_id=row["service_id"],
                service_name=row["service_name"],
                net_sales_rial=row["net_sales_rial"],
            )
            for row in rows
        ]

    def compare_monthly_net_sales(
        self,
        first_month: date,
        second_month: date,
        branch: str | None = None,
    ) -> MonthlyNetSalesComparison:
        """Compare net sales between two calendar months for a branch."""
        branch = self._resolve_branch(branch)
        first_start, first_end = _month_bounds(first_month)
        second_start, second_end = _month_bounds(second_month)
        first_sales = self.direct_net_sales(first_start, first_end, branch=branch)
        second_sales = self.direct_net_sales(second_start, second_end, branch=branch)
        change_rial = second_sales - first_sales
        if first_sales == 0:
            change_pct = None
            explanation: str | None = (
                "Percentage change cannot be calculated because the first "
                "month's net sales is zero."
            )
        else:
            change_pct = change_rial / first_sales * 100
            explanation = None
        return MonthlyNetSalesComparison(
            first_month=first_start,
            second_month=second_start,
            first_month_net_sales_rial=first_sales,
            second_month_net_sales_rial=second_sales,
            change_rial=change_rial,
            change_pct=change_pct,
            percentage_explanation=explanation,
        )

    def get_customer_purchase_history(
        self,
        customer_name: str,
        start_date: date,
        end_date: date,
        branch: str | None = None,
    ) -> list[CustomerPurchaseHistoryLine]:
        """Return finalized invoice line items for a customer in the period."""
        branch = self._resolve_branch(branch)
        query = """
            SELECT
                i.issued AS invoice_date,
                s.id AS service_id,
                s.name AS service_name,
                (
                    l.qty * l.unit_rial * (100 - l.discount_pct) / 100
                )::bigint AS net_amount_rial
            FROM source.invoices i
            JOIN source.customers c ON c.id = i.customer_id
            JOIN source.lines l ON l.invoice_id = i.id
            JOIN source.services s ON s.id = l.service_id
            WHERE c.name = %(customer_name)s
              AND i.status = 'posted'
              AND i.issued >= %(start_date)s
              AND i.issued <= %(end_date)s
              AND c.branch = %(branch)s
            ORDER BY i.issued, i.id, s.id
        """
        with self._conn.cursor(row_factory=dict_row) as cur:
            rows = cur.execute(
                query,
                {
                    "customer_name": customer_name,
                    "start_date": start_date,
                    "end_date": end_date,
                    "branch": branch,
                },
            ).fetchall()
        return [
            CustomerPurchaseHistoryLine(
                invoice_date=row["invoice_date"],
                service_id=row["service_id"],
                service_name=row["service_name"],
                net_amount_rial=row["net_amount_rial"],
            )
            for row in rows
        ]

    def get_active_customers_count(
        self,
        reference_date: date,
        branch: str | None = None,
    ) -> int:
        """Count customers with a posted invoice in the trailing 90-day window.

        The window includes the report day and the 89 days before it, matching
        the CRM-01 policy document.
        """
        branch = self._resolve_branch(branch)
        start_date = reference_date - timedelta(days=89)
        with self._conn.cursor(row_factory=dict_row) as cur:
            row = cur.execute(
                """
                SELECT count(DISTINCT c.id)::int AS active_customers_count
                FROM source.customers c
                WHERE c.branch = %(branch)s
                  AND EXISTS (
                      SELECT 1
                      FROM source.invoices i
                      WHERE i.customer_id = c.id
                        AND i.status = 'posted'
                        AND i.issued >= %(start_date)s
                        AND i.issued <= %(reference_date)s
                  )
                """,
                {
                    "branch": branch,
                    "start_date": start_date,
                    "reference_date": reference_date,
                },
            ).fetchone()
        assert row is not None
        return row["active_customers_count"]