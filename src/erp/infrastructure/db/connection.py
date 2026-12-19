from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row

from erp.infrastructure.config import get_settings


@contextmanager
def get_connection(*, autocommit: bool = True, **kwargs) -> Iterator[psycopg.Connection]:
    """Open a request-scoped connection.

    Runtime connections default to autocommit so single-statement repository
    writes are durable before the HTTP response is returned. Multi-statement
    use cases can wrap work in ``with conn.transaction():``.
    """
    settings = get_settings()
    with psycopg.connect(
        settings.database_url,
        row_factory=dict_row,
        autocommit=autocommit,
        **kwargs,
    ) as conn:
        yield conn


def check_connection() -> None:
    with get_connection() as conn:
        conn.execute("SELECT 1").fetchone()
