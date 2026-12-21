from __future__ import annotations

from datetime import date

import psycopg
import pytest

from erp.infrastructure.db.reporting import PostgresReportingRepository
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
    overview = PostgresReportingRepository(db_conn).get_overview(branch)

    assert overview.branch == branch
    assert overview.customers_count == 75
    assert overview.posted_invoices_count == posted_invoices
    assert overview.active_services_count == 7
    assert overview.net_sales_rial == net_sales


def test_unknown_branch_has_no_customers_or_sales(db_conn: psycopg.Connection) -> None:
    overview = PostgresReportingRepository(db_conn).get_overview("no-such-branch")

    assert overview.branch == "no-such-branch"
    assert overview.customers_count == 0
    assert overview.posted_invoices_count == 0
    assert overview.active_services_count == 7
    assert overview.net_sales_rial == 0


@pytest.mark.parametrize(
    ("branch", "customers_count", "outstanding_balance"),
    [
        (TEHRAN, 74, 207_427_499_500),
        (ISFAHAN, 74, 206_770_936_000),
    ],
)
def test_overdue_report_matches_seeded_data(
    db_conn: psycopg.Connection,
    branch: str,
    customers_count: int,
    outstanding_balance: int,
) -> None:
    repository = PostgresReportingRepository(db_conn)
    reference_date = date(2026, 12, 31)

    overdue_customers = repository.get_overdue_customers(reference_date, branch)
    summary = repository.get_overdue_summary(reference_date, branch)

    assert len(overdue_customers) == customers_count
    assert all(customer.branch == branch for customer in overdue_customers)
    assert all(customer.overdue_balance_rial > 0 for customer in overdue_customers)
    assert [
        customer.overdue_balance_rial for customer in overdue_customers
    ] == sorted(
        (customer.overdue_balance_rial for customer in overdue_customers),
        reverse=True,
    )
    assert sum(
        customer.overdue_balance_rial for customer in overdue_customers
    ) == outstanding_balance
    assert summary.customers_with_overdue_debt_count == customers_count
    assert summary.outstanding_overdue_balance_rial == outstanding_balance


def test_overdue_report_returns_empty_for_unknown_branch(
    db_conn: psycopg.Connection,
) -> None:
    repository = PostgresReportingRepository(db_conn)
    reference_date = date(2026, 12, 31)

    assert repository.get_overdue_customers(reference_date, "no-such-branch") == []
    summary = repository.get_overdue_summary(reference_date, "no-such-branch")
    assert summary.customers_with_overdue_debt_count == 0
    assert summary.outstanding_overdue_balance_rial == 0


@pytest.mark.parametrize(
    ("branch", "expected"),
    [
        (
            TEHRAN,
            [
                (5, 7_927_750_000),
                (6, 4_841_600_000),
                (3, 4_063_000_000),
            ],
        ),
        (
            ISFAHAN,
            [
                (3, 7_373_750_000),
                (5, 7_324_500_000),
                (6, 3_794_400_000),
            ],
        ),
    ],
)
def test_top_services_matches_seeded_data(
    db_conn: psycopg.Connection,
    branch: str,
    expected: list[tuple[int, int]],
) -> None:
    repository = PostgresReportingRepository(db_conn)

    top_services = repository.get_top_services(
        date(2026, 12, 1),
        date(2026, 12, 31),
        branch,
    )

    assert [
        (service.service_id, service.net_sales_rial) for service in top_services
    ] == expected


def test_top_services_breaks_ties_by_smaller_service_id(
    db_conn: psycopg.Connection,
) -> None:
    db_conn.execute(
        """
        INSERT INTO source.services (id, name, unit, price_rial, active)
        VALUES
            (901, 'Service 901', 'unit', 100, true),
            (900, 'Service 900', 'unit', 100, true)
        """
    )
    db_conn.execute(
        """
        INSERT INTO source.customers (id, name, branch, tier)
        VALUES (900, 'Tie Customer', 'tie-branch', 'standard')
        """
    )
    db_conn.execute(
        """
        INSERT INTO source.invoices (id, customer_id, issued, due, status)
        VALUES (9000, 900, DATE '2026-12-10', DATE '2026-12-20', 'posted')
        """
    )
    db_conn.execute(
        """
        INSERT INTO source.lines (invoice_id, service_id, qty, unit_rial, discount_pct)
        VALUES
            (9000, 901, 2, 100, 0),
            (9000, 900, 2, 100, 0)
        """
    )

    repository = PostgresReportingRepository(db_conn)
    top_services = repository.get_top_services(
        date(2026, 12, 10),
        date(2026, 12, 10),
        "tie-branch",
    )

    assert [(service.service_id, service.net_sales_rial) for service in top_services] == [
        (900, 200),
        (901, 200),
    ]


def test_compare_monthly_net_sales_reports_change_and_percentage(
    db_conn: psycopg.Connection,
) -> None:
    repository = PostgresReportingRepository(db_conn)

    comparison = repository.compare_monthly_net_sales(
        date(2026, 11, 15),
        date(2026, 12, 1),
    )

    assert comparison.first_month == date(2026, 11, 1)
    assert comparison.second_month == date(2026, 12, 1)
    assert comparison.first_month_net_sales_rial == 103_201_780_000
    assert comparison.second_month_net_sales_rial == 99_160_900_000
    assert comparison.change_rial == -4_040_880_000
    assert comparison.change_pct == pytest.approx(
        -4_040_880_000 / 103_201_780_000 * 100
    )
    assert comparison.percentage_explanation is None


def test_compare_monthly_net_sales_explains_zero_basis(
    db_conn: psycopg.Connection,
) -> None:
    repository = PostgresReportingRepository(db_conn)

    comparison = repository.compare_monthly_net_sales(
        date(2020, 1, 1),
        date(2026, 12, 1),
    )

    assert comparison.first_month_net_sales_rial == 0
    assert comparison.second_month_net_sales_rial == 99_160_900_000
    assert comparison.change_rial == 99_160_900_000
    assert comparison.change_pct is None
    assert comparison.percentage_explanation is not None
    assert "zero" in comparison.percentage_explanation


def test_customer_purchase_history_returns_posted_line_items_in_period(
    db_conn: psycopg.Connection,
) -> None:
    repository = PostgresReportingRepository(db_conn)

    history = repository.get_customer_purchase_history(
        customer_name="صنایع سپهر 1",
        start_date=date(2026, 11, 1),
        end_date=date(2026, 12, 31),
        branch="تبریز",
    )

    assert len(history) == 14
    assert [
        (line.invoice_date, line.service_id, line.net_amount_rial)
        for line in history
    ] == [
        (date(2026, 11, 10), 4, 140_000_000),
        (date(2026, 11, 10), 5, 950_000_000),
        (date(2026, 12, 11), 2, 2_280_000),
        (date(2026, 12, 11), 3, 726_750_000),
        (date(2026, 12, 18), 4, 133_000_000),
        (date(2026, 12, 18), 5, 361_000_000),
        (date(2026, 12, 19), 1, 27_360_000),
        (date(2026, 12, 19), 2, 18_240_000),
        (date(2026, 12, 21), 2, 2_280_000),
        (date(2026, 12, 21), 3, 403_750_000),
        (date(2026, 12, 28), 3, 161_500_000),
        (date(2026, 12, 28), 4, 133_000_000),
        (date(2026, 12, 29), 6, 323_000_000),
        (date(2026, 12, 29), 7, 36_100_000),
    ]
    assert history[0].service_name == "آموزش کاربران"


def test_customer_purchase_history_respects_period_and_branch(
    db_conn: psycopg.Connection,
) -> None:
    repository = PostgresReportingRepository(db_conn)

    december = repository.get_customer_purchase_history(
        customer_name="آریا گستر",
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 31),
        branch=TEHRAN,
    )
    wrong_branch = repository.get_customer_purchase_history(
        customer_name="آریا گستر",
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 31),
        branch=ISFAHAN,
    )
    empty_period = repository.get_customer_purchase_history(
        customer_name="آریا گستر",
        start_date=date(2020, 1, 1),
        end_date=date(2020, 1, 31),
    )

    assert [
        (line.invoice_date, line.service_id, line.net_amount_rial)
        for line in december
    ] == [
        (date(2026, 12, 21), 5, 769_500_000),
        (date(2026, 12, 21), 6, 122_400_000),
    ]
    assert wrong_branch == []
    assert empty_period == []
