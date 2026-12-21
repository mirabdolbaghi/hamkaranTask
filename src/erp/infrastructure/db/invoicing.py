from __future__ import annotations

from datetime import date

import psycopg
from psycopg.rows import dict_row

from erp.application.invoicing.dto import (
    CreatedInvoice,
    InvoiceDetails,
    InvoiceLine,
    InvoiceSummary,
)
from erp.domain.invoicing.errors import (
    CustomerAlreadyExists,
    CustomerHasInvoices,
)
from erp.domain.invoicing.models import Customer, Service


class PostgresInvoiceRepository:
    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    # ------------------------------------------------------------------
    # Customer and service lookups
    # ------------------------------------------------------------------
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

    # ------------------------------------------------------------------
    # Customer CRUD
    # ------------------------------------------------------------------
    def list_customers(
        self, branch: str, search: str | None = None
    ) -> list[Customer]:
        pattern = f"%{search.strip()}%" if search and search.strip() else None
        with self._conn.cursor(row_factory=dict_row) as cur:
            rows = cur.execute(
                """
                SELECT id, name, branch, tier
                FROM source.customers
                WHERE branch = %(branch)s
                  AND (
                      %(pattern)s::text IS NULL
                      OR name ILIKE %(pattern)s::text
                      OR id::text = %(exact)s
                  )
                ORDER BY id
                """,
                {
                    "branch": branch,
                    "pattern": pattern,
                    "exact": search.strip() if search else "",
                },
            ).fetchall()
        return [
            Customer(
                id=row["id"],
                name=row["name"],
                branch=row["branch"],
                tier=row["tier"],
            )
            for row in rows
        ]

    def create_customer(
        self, *, name: str, branch: str, tier: str
    ) -> Customer:
        with self._conn.transaction():
            with self._conn.cursor(row_factory=dict_row) as cur:
                # Seeded ids are manual integers, so serialize allocation.
                cur.execute(
                    "LOCK TABLE source.customers IN SHARE ROW EXCLUSIVE MODE"
                )
                duplicate = cur.execute(
                    """
                    SELECT id
                    FROM source.customers
                    WHERE branch = %(branch)s AND lower(name) = lower(%(name)s)
                    LIMIT 1
                    """,
                    {"branch": branch, "name": name},
                ).fetchone()
                if duplicate is not None:
                    raise CustomerAlreadyExists(name)
                id_row = cur.execute(
                    "SELECT COALESCE(MAX(id), 0) + 1 AS id FROM source.customers"
                ).fetchone()
                assert id_row is not None
                customer_id = id_row["id"]
                cur.execute(
                    """
                    INSERT INTO source.customers (id, name, branch, tier)
                    VALUES (%(id)s, %(name)s, %(branch)s, %(tier)s)
                    """,
                    {
                        "id": customer_id,
                        "name": name,
                        "branch": branch,
                        "tier": tier,
                    },
                )
        return Customer(
            id=customer_id, name=name, branch=branch, tier=tier
        )

    def update_customer(
        self,
        *,
        customer_id: int,
        branch: str,
        name: str | None,
        tier: str | None,
    ) -> Customer | None:
        with self._conn.transaction():
            with self._conn.cursor(row_factory=dict_row) as cur:
                existing = cur.execute(
                    """
                    SELECT id, name, branch, tier
                    FROM source.customers
                    WHERE id = %(customer_id)s AND branch = %(branch)s
                    FOR UPDATE
                    """,
                    {"customer_id": customer_id, "branch": branch},
                ).fetchone()
                if existing is None:
                    return None
                new_name = name if name is not None else existing["name"]
                new_tier = tier if tier is not None else existing["tier"]
                if new_name != existing["name"]:
                    duplicate = cur.execute(
                        """
                        SELECT id
                        FROM source.customers
                        WHERE branch = %(branch)s
                          AND lower(name) = lower(%(name)s)
                          AND id <> %(customer_id)s
                        LIMIT 1
                        """,
                        {
                            "branch": branch,
                            "name": new_name,
                            "customer_id": customer_id,
                        },
                    ).fetchone()
                    if duplicate is not None:
                        raise CustomerAlreadyExists(new_name)
                cur.execute(
                    """
                    UPDATE source.customers
                    SET name = %(name)s, tier = %(tier)s
                    WHERE id = %(customer_id)s AND branch = %(branch)s
                    """,
                    {
                        "name": new_name,
                        "tier": new_tier,
                        "customer_id": customer_id,
                        "branch": branch,
                    },
                )
        return Customer(
            id=customer_id,
            name=new_name,
            branch=branch,
            tier=new_tier,
        )

    def delete_customer(self, customer_id: int, branch: str) -> bool:
        with self._conn.transaction():
            with self._conn.cursor(row_factory=dict_row) as cur:
                existing = cur.execute(
                    """
                    SELECT id
                    FROM source.customers
                    WHERE id = %(customer_id)s AND branch = %(branch)s
                    FOR UPDATE
                    """,
                    {"customer_id": customer_id, "branch": branch},
                ).fetchone()
                if existing is None:
                    return False
                invoices = cur.execute(
                    """
                    SELECT count(*)::int AS count
                    FROM source.invoices
                    WHERE customer_id = %(customer_id)s
                    """,
                    {"customer_id": customer_id},
                ).fetchone()
                assert invoices is not None
                if invoices["count"] > 0:
                    raise CustomerHasInvoices(customer_id)
                cur.execute(
                    """
                    DELETE FROM source.customers
                    WHERE id = %(customer_id)s AND branch = %(branch)s
                    """,
                    {"customer_id": customer_id, "branch": branch},
                )
        return True

    # ------------------------------------------------------------------
    # Invoice create / read / update / void
    # ------------------------------------------------------------------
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

    def list_invoices(
        self,
        branch: str,
        *,
        customer_id: int | None = None,
        customer_name: str | None = None,
        status: str | None = None,
    ) -> list[InvoiceSummary]:
        with self._conn.cursor(row_factory=dict_row) as cur:
            rows = cur.execute(
                """
                SELECT
                    i.id,
                    i.customer_id,
                    c.name AS customer_name,
                    i.status,
                    i.issued,
                    i.due,
                    COALESCE(
                        sum(l.qty * l.unit_rial * (100 - l.discount_pct) / 100),
                        0
                    )::bigint AS total_rial,
                    count(l.service_id)::int AS lines_count
                FROM source.invoices i
                JOIN source.customers c ON c.id = i.customer_id
                LEFT JOIN source.lines l ON l.invoice_id = i.id
                WHERE c.branch = %(branch)s
                  AND (
                      %(customer_id)s::int IS NULL
                      OR i.customer_id = %(customer_id)s::int
                  )
                  AND (
                      %(customer_name)s::text IS NULL
                      OR c.name = %(customer_name)s::text
                  )
                  AND (
                      %(status)s::text IS NULL
                      OR i.status = %(status)s::text
                  )
                GROUP BY i.id, c.name
                ORDER BY i.issued DESC, i.id DESC
                """,
                {
                    "branch": branch,
                    "customer_id": customer_id,
                    "customer_name": customer_name,
                    "status": status,
                },
            ).fetchall()
        return [
            InvoiceSummary(
                id=row["id"],
                customer_id=row["customer_id"],
                customer_name=row["customer_name"],
                status=row["status"],
                issued=row["issued"],
                due=row["due"],
                total_rial=row["total_rial"],
                lines_count=row["lines_count"],
            )
            for row in rows
        ]

    def get_invoice(
        self, invoice_id: int, branch: str
    ) -> InvoiceDetails | None:
        with self._conn.cursor(row_factory=dict_row) as cur:
            header = cur.execute(
                """
                SELECT
                    i.id,
                    i.customer_id,
                    c.name AS customer_name,
                    i.status,
                    i.issued,
                    i.due
                FROM source.invoices i
                JOIN source.customers c ON c.id = i.customer_id
                WHERE i.id = %(invoice_id)s AND c.branch = %(branch)s
                """,
                {"invoice_id": invoice_id, "branch": branch},
            ).fetchone()
            if header is None:
                return None
            line_rows = cur.execute(
                """
                SELECT
                    l.service_id,
                    s.name AS service_name,
                    l.qty AS quantity,
                    l.unit_rial,
                    l.discount_pct,
                    (l.qty * l.unit_rial * (100 - l.discount_pct) / 100)::bigint
                        AS net_rial
                FROM source.lines l
                JOIN source.services s ON s.id = l.service_id
                WHERE l.invoice_id = %(invoice_id)s
                ORDER BY l.service_id
                """,
                {"invoice_id": invoice_id},
            ).fetchall()
        lines = tuple(
            InvoiceLine(
                service_id=row["service_id"],
                service_name=row["service_name"],
                quantity=row["quantity"],
                unit_rial=row["unit_rial"],
                discount_pct=row["discount_pct"],
                net_rial=row["net_rial"],
            )
            for row in line_rows
        )
        return InvoiceDetails(
            id=header["id"],
            customer_id=header["customer_id"],
            customer_name=header["customer_name"],
            status=header["status"],
            issued=header["issued"],
            due=header["due"],
            total_rial=sum(line.net_rial for line in lines),
            lines=lines,
        )

    def update_invoice(
        self,
        *,
        invoice_id: int,
        branch: str,
        customer: Customer,
        service: Service,
        quantity: int,
        discount_pct: int,
        issued: date,
        due: date,
        total_rial: int,
    ) -> InvoiceDetails | None:
        del total_rial  # Recomputed from persisted lines when reading back.
        with self._conn.transaction():
            with self._conn.cursor(row_factory=dict_row) as cur:
                header = cur.execute(
                    """
                    SELECT i.id, i.status
                    FROM source.invoices i
                    JOIN source.customers c ON c.id = i.customer_id
                    WHERE i.id = %(invoice_id)s AND c.branch = %(branch)s
                    FOR UPDATE OF i
                    """,
                    {"invoice_id": invoice_id, "branch": branch},
                ).fetchone()
                if header is None or header["status"] != "posted":
                    return None
                cur.execute(
                    """
                    UPDATE source.invoices
                    SET customer_id = %(customer_id)s, due = %(due)s
                    WHERE id = %(invoice_id)s
                    """,
                    {
                        "customer_id": customer.id,
                        "due": due,
                        "invoice_id": invoice_id,
                    },
                )
                cur.execute(
                    "DELETE FROM source.lines WHERE invoice_id = %(invoice_id)s",
                    {"invoice_id": invoice_id},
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
        return self.get_invoice(invoice_id, branch)

    def void_invoice(
        self, invoice_id: int, branch: str
    ) -> InvoiceDetails | None:
        with self._conn.transaction():
            with self._conn.cursor(row_factory=dict_row) as cur:
                row = cur.execute(
                    """
                    UPDATE source.invoices i
                    SET status = 'void'
                    WHERE i.id = %(invoice_id)s
                      AND EXISTS (
                          SELECT 1
                          FROM source.customers c
                          WHERE c.id = i.customer_id
                            AND c.branch = %(branch)s
                      )
                    RETURNING i.id
                    """,
                    {"invoice_id": invoice_id, "branch": branch},
                ).fetchone()
                if row is None:
                    return None
        return self.get_invoice(invoice_id, branch)
