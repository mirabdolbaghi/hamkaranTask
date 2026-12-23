from __future__ import annotations

import shutil
from pathlib import Path

import psycopg
import pytest

from erp.infrastructure.db.migrate import MIGRATIONS_DIR, apply_migrations
from tests.support import EXPECTED_MIGRATION_VERSIONS as EXPECTED_VERSIONS


def _migration_rows(conn: psycopg.Connection) -> list[tuple[str, str]]:
    return conn.execute(
        "SELECT version, checksum FROM public.schema_migrations ORDER BY version"
    ).fetchall()


def test_fresh_database_applies_migrations_in_order(test_database_url: str) -> None:
    with psycopg.connect(test_database_url, autocommit=True) as conn:
        applied = apply_migrations(conn)
        rows = _migration_rows(conn)
        schemas = {
            row[0]
            for row in conn.execute(
                """
                SELECT schema_name
                FROM information_schema.schemata
                WHERE schema_name IN ('source', 'identity', 'knowledge', 'agent', 'public')
                """
            ).fetchall()
        }
        vector_extension = conn.execute(
            "SELECT extname FROM pg_extension WHERE extname = 'vector'"
        ).fetchone()

    assert applied == EXPECTED_VERSIONS
    assert [row[0] for row in rows] == EXPECTED_VERSIONS
    assert all(len(row[1]) == 64 for row in rows)
    assert schemas == {"source", "identity", "knowledge", "agent", "public"}
    assert vector_extension == ("vector",)


def test_migrations_are_idempotent(test_database_url: str) -> None:
    with psycopg.connect(test_database_url, autocommit=True) as conn:
        first = apply_migrations(conn)
        second = apply_migrations(conn)
        rows = _migration_rows(conn)

    assert first == EXPECTED_VERSIONS
    assert second == []
    assert len(rows) == len(EXPECTED_VERSIONS)


def test_apply_migrations_requires_autocommit(test_database_url: str) -> None:
    with psycopg.connect(test_database_url, autocommit=False) as conn:
        with pytest.raises(ValueError, match="autocommit"):
            apply_migrations(conn)


def test_modified_applied_migration_is_rejected(
    test_database_url: str,
    tmp_path: Path,
) -> None:
    migrations = tmp_path / "migrations"
    shutil.copytree(MIGRATIONS_DIR, migrations)

    with psycopg.connect(test_database_url, autocommit=True) as conn:
        assert apply_migrations(conn, directory=migrations) == EXPECTED_VERSIONS
        before = _migration_rows(conn)

        seed = migrations / "0002_seed_base_data.sql"
        seed.write_text(
            seed.read_text(encoding="utf-8") + "\n-- modified after apply\n",
            encoding="utf-8",
        )

        with pytest.raises(RuntimeError, match="modified after being applied"):
            apply_migrations(conn, directory=migrations)

        after = _migration_rows(conn)

    assert after == before


def test_failed_migration_is_rolled_back(
    test_database_url: str,
    tmp_path: Path,
) -> None:
    migrations = tmp_path / "migrations"
    migrations.mkdir()
    (migrations / "0001_good.sql").write_text(
        "CREATE TABLE good_table (id int PRIMARY KEY);",
        encoding="utf-8",
    )
    (migrations / "0002_bad.sql").write_text(
        "CREATE TABLE partial_table (id int PRIMARY KEY);\n"
        "INSERT INTO missing_table VALUES (1);\n",
        encoding="utf-8",
    )

    with psycopg.connect(test_database_url, autocommit=True) as conn:
        with pytest.raises(psycopg.Error):
            apply_migrations(conn, directory=migrations)

        versions = [row[0] for row in _migration_rows(conn)]
        good = conn.execute("SELECT to_regclass('public.good_table')").fetchone()[0]
        partial = conn.execute("SELECT to_regclass('public.partial_table')").fetchone()[0]

    assert versions == ["0001_good"]
    assert good is not None
    assert partial is None
