from __future__ import annotations

import psycopg
from fastapi.testclient import TestClient


def _login(client: TestClient, username: str, password: str) -> None:
    response = client.post(
        "/api/auth/login", json={"username": username, "password": password}
    )
    assert response.status_code == 200


def test_sales_expert_creates_invoice_row_and_line(
    api_client: TestClient,
    db_conn: psycopg.Connection,
) -> None:
    _login(api_client, "user1", "demo1-erp")

    response = api_client.post(
        "/api/invoices",
        json={
            "customer_id": 1,
            "service_id": 1,
            "quantity": 10,
            "discount_pct": 10,
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["customer_id"] == 1
    assert body["service_id"] == 1
    assert body["quantity"] == 10
    assert body["unit_rial"] == 3_200_000
    assert body["discount_pct"] == 10
    assert body["total_rial"] == 28_800_000
    assert body["status"] == "posted"

    invoice_row = db_conn.execute(
        """
        SELECT customer_id, status
        FROM source.invoices
        WHERE id = %s
        """,
        (body["id"],),
    ).fetchone()
    line_row = db_conn.execute(
        """
        SELECT service_id, qty, unit_rial, discount_pct
        FROM source.lines
        WHERE invoice_id = %s
        """,
        (body["id"],),
    ).fetchone()

    assert invoice_row == {"customer_id": 1, "status": "posted"}
    assert line_row == {
        "service_id": 1,
        "qty": 10,
        "unit_rial": 3_200_000,
        "discount_pct": 10,
    }
    assert db_conn.execute("SELECT count(*) AS n FROM source.invoices").fetchone()[
        "n"
    ] == 6001


def test_sales_expert_creates_invoice_by_names(
    api_client: TestClient,
    db_conn: psycopg.Connection,
) -> None:
    _login(api_client, "user1", "demo1-erp")

    response = api_client.post(
        "/api/invoices",
        json={
            "customer_name": "آریا گستر",
            "service_name": "اشتراک مالی",
            "quantity": 10,
            "discount_pct": 10,
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["customer_id"] == 1
    assert body["service_id"] == 1
    assert body["customer_name"] == "آریا گستر"
    assert body["service_name"] == "اشتراک مالی"
    assert body["total_rial"] == 28_800_000
    assert db_conn.execute(
        "SELECT count(*) AS n FROM source.invoices"
    ).fetchone()["n"] == 6001


def test_invoice_creation_rejects_inactive_service_and_other_branch(
    api_client: TestClient,
    db_conn: psycopg.Connection,
) -> None:
    _login(api_client, "user3", "demo3-erp")

    inactive = api_client.post(
        "/api/invoices",
        json={"customer_id": 2, "service_id": 8, "quantity": 1},
    )
    other_branch = api_client.post(
        "/api/invoices",
        json={"customer_id": 1, "service_id": 1, "quantity": 1},
    )

    assert inactive.status_code == 422
    assert other_branch.status_code == 404
    assert db_conn.execute("SELECT count(*) AS n FROM source.invoices").fetchone()[
        "n"
    ] == 6000


def test_analyst_cannot_create_invoice_in_database(
    api_client: TestClient,
    db_conn: psycopg.Connection,
) -> None:
    _login(api_client, "user2", "demo2-erp")

    response = api_client.post(
        "/api/invoices",
        json={"customer_id": 1, "service_id": 1, "quantity": 1},
    )

    assert response.status_code == 403
    assert db_conn.execute("SELECT count(*) AS n FROM source.invoices").fetchone()[
        "n"
    ] == 6000
