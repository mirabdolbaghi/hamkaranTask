from __future__ import annotations

from datetime import date

import psycopg
from psycopg.rows import dict_row

from erp.application.invoicing.dto import CreatedInvoice
from erp.domain.invoicing.models import Customer, Service


class PostgresInvoiceRepository:
    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    def get_customer(self, customer_id: int) -> Customer | None:
        with self._conn.cursor(row_factory=dict_row) as cur:
            row = cur.execute(
                """
                SELECT id, name, branch, tier
                FROM source.customers
                WHERE id = %(customer_id)s
                """,
                {"customer_id": customer_id},
            ).fetchone()
        if row is None:
            return None
        return Customer(
            id=row["id"],
            name=row["name"],
            branch=row["branch"],
            tier=row["tier"],
        )

    def get_customer_by_name(self, customer_name: str) -> Customer | None:
        with self._conn.cursor(row_factory=dict_row) as cur:
            row = cur.execute(
                """
                SELECT id, name, branch, tier
                FROM source.customers
                WHERE name = %(customer_name)s
                ORDER BY id
                LIMIT 1
                """,
                {"customer_name": customer_name},
            ).fetchone()
        if row is None:
            return None
        return Customer(
            id=row["id"],
            name=row["name"],
            branch=row["branch"],
            tier=row["tier"],
        )

    def get_service(self, service_id: int) -> Service | None:
        with self._conn.cursor(row_factory=dict_row) as cur:
            row = cur.execute(
                """
                SELECT id, name, unit, price_rial, active
                FROM source.services
                WHERE id = %(service_id)s
                """,
                {"service_id": service_id},
            ).fetchone()
        if row is None:
            return None
        return Service(
            id=row["id"],
            name=row["name"],
            unit=row["unit"],
            price_rial=row["price_rial"],
            active=row["active"],
        )

    def get_service_by_name(self, service_name: str) -> Service | None:
        with self._conn.cursor(row_factory=dict_row) as cur:
            row = cur.execute(
                """
                SELECT id, name, unit, price_rial, active
                FROM source.services
                WHERE name = %(service_name)s
                ORDER BY id
                LIMIT 1
                """,
                {"service_name": service_name},
            ).fetchone()
        if row is None:
            return None
        return Service(
            id=row["id"],
            name=row["name"],
            unit=row["unit"],
            price_rial=row["price_rial"],
            active=row["active"],
        )

    def create_invoice(
        self,
        *,
        customer: Customer,
        service: Service,
        quantity: int,
        discount_pct: int,
        issued: date,
        due: date,
        total_rial: int,
    ) -> CreatedInvoice:
        with self._conn.transaction():
            # Existing seeded ids are manual integers, so serialize allocation.
            with self._conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    "LOCK TABLE source.invoices IN SHARE ROW EXCLUSIVE MODE"
                )
                id_row = cur.execute(
                    "SELECT COALESCE(MAX(id), 0) + 1 AS id FROM source.invoices"
                ).fetchone()
                assert id_row is not None
                invoice_id = id_row["id"]
                cur.execute(
                    """
                    INSERT INTO source.invoices
                        (id, customer_id, issued, due, status)
                    VALUES
                        (%(id)s, %(customer_id)s, %(issued)s, %(due)s, 'posted')
                    """,
                    {
                        "id": invoice_id,
                        "customer_id": customer.id,
                        "issued": issued,
                        "due": due,
                    },
                )
                cur.execute(
                    """
                    INSERT INTO source.lines
                        (invoice_id, service_id, qty, unit_rial, discount_pct)
                    VALUES
                        (%(invoice_id)s, %(service_id)s, %(qty)s,
                         %(unit_rial)s, %(discount_pct)s)
                    """,
                    {
                        "invoice_id": invoice_id,
                        "service_id": service.id,
                        "qty": quantity,
                        "unit_rial": service.price_rial,
                        "discount_pct": discount_pct,
                    },
                )
        return CreatedInvoice(
            id=invoice_id,
            customer_id=customer.id,
            customer_name=customer.name,
            service_id=service.id,
            service_name=service.name,
            quantity=quantity,
            unit_rial=service.price_rial,
            discount_pct=discount_pct,
            total_rial=total_rial,
            status="posted",
            issued=issued,
            due=due,
        )
