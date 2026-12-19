from __future__ import annotations

import psycopg
import pytest

from erp.infrastructure.db.reporting import PostgresBranchOverviewRepository
from tests.support import ISFAHAN, TEHRAN


@pytest.mark.parametrize(
    ("branch", "posted_invoices", "net_sales"),
    [
        (TEHRAN, 1388, 581_875_924_000),
        (ISFAHAN, 1432, 579_174_889_000),
    ],
)
def test_branch_overview_matches_seeded_data(
    db_conn: psycopg.Connection,
    branch: str,
    posted_invoices: int,
    net_sales: int,
) -> None:
    overview = PostgresBranchOverviewRepository(db_conn).get_overview(branch)

    assert overview.branch == branch
    assert overview.customers_count == 75
    assert overview.posted_invoices_count == posted_invoices
    assert overview.active_services_count == 7
    assert overview.net_sales_rial == net_sales


def test_unknown_branch_has_no_customers_or_sales(db_conn: psycopg.Connection) -> None:
    overview = PostgresBranchOverviewRepository(db_conn).get_overview("no-such-branch")

    assert overview.branch == "no-such-branch"
    assert overview.customers_count == 0
    assert overview.posted_invoices_count == 0
    assert overview.active_services_count == 7
    assert overview.net_sales_rial == 0
