from __future__ import annotations

import os
import shutil
import tempfile
import uuid
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from psycopg import sql
from psycopg.rows import dict_row

from erp.infrastructure.config import get_settings
from erp.infrastructure.db.migrate import apply_migrations
from tests.support import EXPECTED_MIGRATION_VERSIONS, TestHashEmbedder


@pytest.fixture(scope="session")
def postgres_base_url() -> Iterator[str]:
    """Use an external test server, or start an embedded PostgreSQL instance.

    ``TEST_DATABASE_URL`` and ``DATABASE_URL`` take precedence. When neither is
    set (for example during a Docker image build), ``pgserver`` provides a
    temporary PostgreSQL 16 server for the test session.
    """
    configured = os.getenv("TEST_DATABASE_URL") or os.getenv("DATABASE_URL")
    if configured:
        yield configured
        return

    import pgserver

    temp_root = Path(tempfile.mkdtemp(prefix="erp_test_pg_"))
    server = pgserver.get_server(temp_root / "pgdata", cleanup_mode="delete")
    try:
        yield server.get_uri()
    finally:
        server.cleanup()
        shutil.rmtree(temp_root, ignore_errors=True)


@pytest.fixture
def test_database_url(postgres_base_url: str) -> Iterator[str]:
    """Create a throwaway database on the test PostgreSQL server for one test."""
    base_url = postgres_base_url
    database_name = f"erp_test_{uuid.uuid4().hex[:12]}"
    try:
        admin = psycopg.connect(base_url, autocommit=True)
    except psycopg.OperationalError as exc:
        pytest.skip(f"PostgreSQL is unavailable: {exc}")

    try:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database_name)))
        url = psycopg.conninfo.make_conninfo(base_url, dbname=database_name)
        try:
            yield url
        finally:
            try:
                admin.execute(
                    sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(
                        sql.Identifier(database_name)
                    )
                )
            except psycopg.Error:
                pass
    finally:
        admin.close()


@pytest.fixture
def migrated_database_url(test_database_url: str) -> str:
    with psycopg.connect(test_database_url, autocommit=True) as conn:
        applied = apply_migrations(conn)
    assert applied == EXPECTED_MIGRATION_VERSIONS
    return test_database_url


@pytest.fixture
def db_conn(migrated_database_url: str) -> Iterator[psycopg.Connection]:
    with psycopg.connect(
        migrated_database_url,
        autocommit=True,
        row_factory=dict_row,
    ) as conn:
        yield conn


@pytest.fixture
def api_app(migrated_database_url: str, monkeypatch: pytest.MonkeyPatch):
    from erp.presentation.api.app import create_app

    monkeypatch.setenv("DATABASE_URL", migrated_database_url)
    monkeypatch.setenv("SESSION_COOKIE_NAME", "erp_session")
    monkeypatch.setenv("SESSION_TTL_HOURS", "12")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    get_settings.cache_clear()

    from erp.presentation.api.dependencies import get_text_embedder

    application = create_app()
    application.dependency_overrides[get_text_embedder] = lambda: TestHashEmbedder()
    yield application
    get_settings.cache_clear()


@pytest.fixture
def api_client(api_app):
    from fastapi.testclient import TestClient

    with TestClient(api_app) as client:
        yield client
