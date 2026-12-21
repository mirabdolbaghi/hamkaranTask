from __future__ import annotations

from datetime import date, timedelta

import psycopg


def _direct_net_sales(
    conn: psycopg.Connection,
    start_date: date,
    end_date: date,
    service_id: int | None = None,
    branch: str | None = None,
) -> int:
    row = conn.execute(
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


def test_net_sales_includes_both_period_boundaries(
    db_conn: psycopg.Connection,
) -> None:
    start_date = date(2026, 12, 1)
    end_date = date(2026, 12, 31)

    total = db_conn.execute(
        "SELECT source.net_sales(%s, %s) AS total",
        (start_date, end_date),
    ).fetchone()["total"]

    assert total == 99_160_900_000
    assert total == _direct_net_sales(db_conn, start_date, end_date)

    boundary = db_conn.execute(
        """
        SELECT issued
        FROM source.invoices
        WHERE status = 'posted'
        ORDER BY issued
        LIMIT 1
        """
    ).fetchone()["issued"]

    for period_start, period_end in (
        (boundary, boundary),
        (boundary, boundary + timedelta(days=1)),
        (boundary - timedelta(days=1), boundary),
    ):
        period_total = db_conn.execute(
            "SELECT source.net_sales(%s, %s) AS total",
            (period_start, period_end),
        ).fetchone()["total"]
        assert period_total == _direct_net_sales(
            db_conn, period_start, period_end
        )

    assert db_conn.execute(
        "SELECT source.net_sales(%s, %s) AS total",
        (boundary, boundary),
    ).fetchone()["total"] > 0


def test_net_sales_can_be_filtered_by_service(
    db_conn: psycopg.Connection,
) -> None:
    start_date = date(2026, 12, 1)
    end_date = date(2026, 12, 31)

    service_ids = [
        row["service_id"]
        for row in db_conn.execute(
            """
            SELECT DISTINCT l.service_id
            FROM source.lines l
            JOIN source.invoices i ON i.id = l.invoice_id
            WHERE i.status = 'posted'
              AND i.issued BETWEEN %s AND %s
            ORDER BY l.service_id
            LIMIT 3
            """,
            (start_date, end_date),
        ).fetchall()
    ]
    assert service_ids

    for service_id in service_ids:
        total = db_conn.execute(
            "SELECT source.net_sales(%s, %s, %s) AS total",
            (start_date, end_date, service_id),
        ).fetchone()["total"]

        assert total == _direct_net_sales(
            db_conn, start_date, end_date, service_id
        )


def test_net_sales_returns_zero_for_empty_period_or_unknown_service(
    db_conn: psycopg.Connection,
) -> None:
    empty_period = db_conn.execute(
        "SELECT source.net_sales(%s, %s) AS total",
        (date(2020, 1, 1), date(2020, 1, 2)),
    ).fetchone()["total"]
    unknown_service = db_conn.execute(
        "SELECT source.net_sales(%s, %s, %s) AS total",
        (date(2026, 12, 1), date(2026, 12, 31), 999),
    ).fetchone()["total"]

    assert empty_period == 0
    assert unknown_service == 0
