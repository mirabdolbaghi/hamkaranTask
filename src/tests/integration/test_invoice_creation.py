from __future__ import annotations

from datetime import date

import psycopg
import pytest

from erp.application.invoicing.dto import CreateInvoiceCommand
from erp.application.invoicing.service import CreateInvoice
from erp.domain.identity.errors import PermissionDenied
from erp.domain.identity.models import Role
from erp.domain.invoicing.errors import CustomerNotFound, ServiceInactive
from erp.infrastructure.db.invoicing import PostgresInvoiceRepository
from tests.support import ISFAHAN, TEHRAN, make_user

ISSUE_DATE = date(2026, 12, 31)


def _use_case(db_conn: psycopg.Connection) -> CreateInvoice:
    return CreateInvoice(
        PostgresInvoiceRepository(db_conn),
        clock=lambda: ISSUE_DATE,
    )


def test_sales_expert_creates_invoice_row_and_line(
    db_conn: psycopg.Connection,
) -> None:
    user = make_user(1, "user1", role=Role.SALES_EXPERT, branch=TEHRAN)

    body = _use_case(db_conn).execute(
        user,
        CreateInvoiceCommand(
            customer_id=1,
            service_id=1,
            quantity=10,
            discount_pct=10,
        ),
    )

    assert body.customer_id == 1
    assert body.service_id == 1
    assert body.quantity == 10
    assert body.unit_rial == 3_200_000
    assert body.discount_pct == 10
    assert body.total_rial == 28_800_000
    assert body.status == "posted"
    assert body.issued == ISSUE_DATE
    assert body.due == date(2027, 1, 30)

    invoice_row = db_conn.execute(
        """
        SELECT customer_id, status
        FROM source.invoices
        WHERE id = %s
        """,
        (body.id,),
    ).fetchone()
    line_row = db_conn.execute(
        """
        SELECT service_id, qty, unit_rial, discount_pct
        FROM source.lines
        WHERE invoice_id = %s
        """,
        (body.id,),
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
    db_conn: psycopg.Connection,
) -> None:
    user = make_user(1, "user1", role=Role.SALES_EXPERT, branch=TEHRAN)

    body = _use_case(db_conn).execute(
        user,
        CreateInvoiceCommand(
            customer_name="آریا گستر",
            service_name="اشتراک مالی",
            quantity=10,
            discount_pct=10,
        ),
    )

    assert body.customer_id == 1
    assert body.service_id == 1
    assert body.customer_name == "آریا گستر"
    assert body.service_name == "اشتراک مالی"
    assert body.total_rial == 28_800_000
    assert db_conn.execute(
        "SELECT count(*) AS n FROM source.invoices"
    ).fetchone()["n"] == 6001


def test_invoice_creation_rejects_inactive_service_and_other_branch(
    db_conn: psycopg.Connection,
) -> None:
    user = make_user(3, "user3", role=Role.SALES_EXPERT, branch=ISFAHAN)
    use_case = _use_case(db_conn)

    with pytest.raises(ServiceInactive):
        use_case.execute(
            user,
            CreateInvoiceCommand(
                customer_id=2, service_id=8, quantity=1
            ),
        )
    with pytest.raises(CustomerNotFound):
        use_case.execute(
            user,
            CreateInvoiceCommand(
                customer_id=1, service_id=1, quantity=1
            ),
        )

    assert db_conn.execute("SELECT count(*) AS n FROM source.invoices").fetchone()[
        "n"
    ] == 6000


def test_analyst_cannot_create_invoice_in_database(
    db_conn: psycopg.Connection,
) -> None:
    user = make_user(2, "user2", role=Role.ANALYST, branch=TEHRAN)

    with pytest.raises(PermissionDenied):
        _use_case(db_conn).execute(
            user,
            CreateInvoiceCommand(
                customer_id=1, service_id=1, quantity=1
            ),
        )

    assert db_conn.execute("SELECT count(*) AS n FROM source.invoices").fetchone()[
        "n"
    ] == 6000
