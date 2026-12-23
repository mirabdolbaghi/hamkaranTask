from __future__ import annotations

import psycopg

from erp.infrastructure.identity.security import ScryptPasswordHasher
from tests.support import ISFAHAN, TEHRAN


def test_reference_data_matches_expected_totals(db_conn: psycopg.Connection) -> None:
    counts = db_conn.execute(
        """
        SELECT
            (SELECT count(*) FROM source.invoices) AS invoices,
            (SELECT count(*) FROM source.lines) AS service_lines,
            (SELECT count(*) FROM source.payments) AS payments
        """
    ).fetchone()
    december_sales = db_conn.execute(
        """
        SELECT sum(l.qty * l.unit_rial * (100 - l.discount_pct) / 100)::bigint
            AS december_sales_rial
        FROM source.invoices i
        JOIN source.lines l ON l.invoice_id = i.id
        WHERE i.status = 'posted'
          AND i.issued >= DATE '2026-12-01'
          AND i.issued < DATE '2027-01-01'
        """
    ).fetchone()

    assert counts == {"invoices": 6000, "service_lines": 12000, "payments": 5577}
    assert december_sales["december_sales_rial"] == 99_160_900_000


def test_identity_seed_contains_demo_users(db_conn: psycopg.Connection) -> None:
    rows = db_conn.execute(
        """
        SELECT id, username, password_hash, role, branch, display_name, is_active
        FROM identity.users
        ORDER BY id
        """
    ).fetchall()

    assert [
        (row["id"], row["username"], row["role"], row["branch"], row["is_active"])
        for row in rows
    ] == [
        (1, "user1", "sales_expert", TEHRAN, True),
        (2, "user2", "analyst", TEHRAN, True),
        (3, "user3", "sales_expert", ISFAHAN, True),
        (4, "user4", "manager", TEHRAN, True),
    ]
    assert all(row["display_name"] for row in rows)

    hasher = ScryptPasswordHasher()
    passwords = {
        1: "demo1-erp",
        2: "demo2-erp",
        3: "demo3-erp",
        4: "demo4-erp",
    }
    for row in rows:
        assert row["password_hash"].startswith("scrypt$")
        assert row["password_hash"] != passwords[row["id"]]
        assert hasher.verify(passwords[row["id"]], row["password_hash"])
        assert not hasher.verify("wrong-password", row["password_hash"])
