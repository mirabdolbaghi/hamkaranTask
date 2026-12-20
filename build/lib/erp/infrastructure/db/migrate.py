"""Apply versioned SQL migrations to the ERP database.

Usage:
    python -m erp.infrastructure.db.migrate

Migration files live in ``erp/infrastructure/db/migrations`` and are named
``NNNN_description.sql``. They are applied once, in filename order, inside
individual transactions and recorded in ``public.schema_migrations`` together
with a SHA-256 checksum. Applied migrations must not be modified; add a new
migration instead.
"""

from __future__ import annotations

import hashlib
import logging
import re
import sys
from pathlib import Path

import psycopg

from erp.infrastructure.config import get_settings

logger = logging.getLogger("erp.migrate")

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
MIGRATION_FILENAME = re.compile(r"^\d{4}_[a-z0-9_]+\.sql$")
# Fixed key so concurrent app containers serialize their migration runs.
ADVISORY_LOCK_KEY = 0x45525001

CREATE_MIGRATIONS_TABLE = """
CREATE TABLE IF NOT EXISTS public.schema_migrations (
    version text PRIMARY KEY,
    checksum text NOT NULL,
    applied_at timestamptz NOT NULL DEFAULT now()
)
"""


def discover_migrations(directory: Path = MIGRATIONS_DIR) -> list[Path]:
    if not directory.is_dir():
        raise RuntimeError(f"migrations directory not found: {directory}")

    files = sorted(path for path in directory.glob("*.sql") if path.is_file())
    invalid = [path.name for path in files if not MIGRATION_FILENAME.match(path.name)]
    if invalid:
        raise RuntimeError(
            "invalid migration filename(s): "
            + ", ".join(invalid)
            + " (expected NNNN_lowercase_name.sql)"
        )
    return files


def checksum(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def apply_migrations(
    conn: psycopg.Connection, directory: Path = MIGRATIONS_DIR
) -> list[str]:
    """Apply pending migrations and return the versions applied by this call.

    ``conn`` must be in autocommit mode; each migration is wrapped in its own
    transaction by this function.
    """
    if not conn.autocommit:
        raise ValueError("apply_migrations requires an autocommit connection")

    files = discover_migrations(directory)
    applied: list[str] = []

    with conn.cursor() as cur:
        cur.execute("SELECT pg_advisory_lock(%s)", (ADVISORY_LOCK_KEY,))
        try:
            cur.execute(CREATE_MIGRATIONS_TABLE)
            cur.execute("SELECT version, checksum FROM public.schema_migrations")
            recorded = dict(cur.fetchall())

            for path in files:
                version = path.stem
                digest = checksum(path)

                if version in recorded:
                    if recorded[version] != digest:
                        raise RuntimeError(
                            f"migration {version} was modified after being applied "
                            f"(recorded checksum {recorded[version]}, current {digest})"
                        )
                    continue

                sql = path.read_text(encoding="utf-8")
                with conn.transaction():
                    cur.execute(sql)
                    cur.execute(
                        "INSERT INTO public.schema_migrations (version, checksum) "
                        "VALUES (%s, %s)",
                        (version, digest),
                    )
                logger.info("applied migration %s", version)
                applied.append(version)
        finally:
            cur.execute("SELECT pg_advisory_unlock(%s)", (ADVISORY_LOCK_KEY,))

    return applied


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    with psycopg.connect(get_settings().database_url, autocommit=True) as conn:
        applied = apply_migrations(conn)

    if applied:
        logger.info("applied %d migration(s): %s", len(applied), ", ".join(applied))
    else:
        logger.info("database schema is up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
