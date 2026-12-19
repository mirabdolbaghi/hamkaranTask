from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import psycopg

from erp.domain.identity.models import Role, Session
from erp.infrastructure.identity.repositories import (
    PostgresSessionRepository,
    PostgresUserRepository,
)
from tests.support import ISFAHAN, TEHRAN

NOW = datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc)


def test_user_repository_reads_seeded_users(db_conn: psycopg.Connection) -> None:
    repo = PostgresUserRepository(db_conn)

    user = repo.get_by_username("user1")
    assert user is not None
    assert user.id == 1
    assert user.username == "user1"
    assert user.role is Role.SALES_EXPERT
    assert user.branch == TEHRAN
    assert user.is_active is True
    assert user.password_hash.startswith("scrypt$")

    analyst = repo.get_by_username("user2")
    assert analyst is not None
    assert analyst.role is Role.ANALYST
    assert analyst.branch == TEHRAN

    isfahan = repo.get_by_id(3)
    assert isfahan is not None
    assert isfahan.username == "user3"
    assert isfahan.role is Role.SALES_EXPERT
    assert isfahan.branch == ISFAHAN


def test_user_repository_returns_none_for_missing_users(
    db_conn: psycopg.Connection,
) -> None:
    repo = PostgresUserRepository(db_conn)

    assert repo.get_by_username("missing") is None
    # The repository query is exact; username normalization is the service's job.
    assert repo.get_by_username("USER1") is None
    assert repo.get_by_id(999) is None


def test_session_repository_roundtrip_and_revoke(db_conn: psycopg.Connection) -> None:
    repo = PostgresSessionRepository(db_conn)
    token_hash = uuid.uuid4().hex + uuid.uuid4().hex
    created_at = NOW
    expires_at = NOW + timedelta(hours=12)

    repo.save(
        Session(
            token_hash=token_hash,
            user_id=1,
            created_at=created_at,
            expires_at=expires_at,
        )
    )

    loaded = repo.get_by_token_hash(token_hash)
    assert loaded is not None
    assert loaded.token_hash == token_hash
    assert loaded.user_id == 1
    assert loaded.created_at == created_at
    assert loaded.expires_at == expires_at
    assert loaded.revoked_at is None
    assert loaded.is_valid(NOW)

    revoked_at = NOW + timedelta(minutes=15)
    repo.revoke(token_hash, revoked_at)

    loaded = repo.get_by_token_hash(token_hash)
    assert loaded is not None
    assert loaded.revoked_at == revoked_at
    assert not loaded.is_valid(revoked_at)

    repo.revoke(token_hash, NOW + timedelta(hours=1))
    loaded = repo.get_by_token_hash(token_hash)
    assert loaded is not None
    assert loaded.revoked_at == revoked_at


def test_session_repository_handles_missing_token(db_conn: psycopg.Connection) -> None:
    repo = PostgresSessionRepository(db_conn)

    assert repo.get_by_token_hash("0" * 64) is None
    repo.revoke("0" * 64, NOW)
