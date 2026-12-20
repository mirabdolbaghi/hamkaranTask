from __future__ import annotations

import psycopg
from psycopg.rows import dict_row

from erp.application.reporting.dto import BranchOverview

_OVERVIEW_SQL = """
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


class PostgresBranchOverviewRepository:
    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    def get_overview(self, branch: str) -> BranchOverview:
        with self._conn.cursor(row_factory=dict_row) as cur:
            cur.execute(_OVERVIEW_SQL, {"branch": branch})
            row = cur.fetchone()
        assert row is not None
        return BranchOverview(
            branch=row["branch"],
            customers_count=row["customers_count"],
            posted_invoices_count=row["posted_invoices_count"],
            active_services_count=row["active_services_count"],
            net_sales_rial=row["net_sales_rial"],
        )
