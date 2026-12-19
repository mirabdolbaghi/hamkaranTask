from __future__ import annotations

from datetime import datetime

import psycopg
from psycopg.rows import dict_row

from erp.domain.identity.models import Role, Session, User

_USER_COLUMNS = "id, username, password_hash, role, branch, display_name, is_active"


def _row_to_user(row: dict) -> User:
    return User(
        id=row["id"],
        username=row["username"],
        password_hash=row["password_hash"],
        role=Role(row["role"]),
        branch=row["branch"],
        display_name=row["display_name"],
        is_active=row["is_active"],
    )


class PostgresUserRepository:
    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    def get_by_username(self, username: str) -> User | None:
        with self._conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                f"SELECT {_USER_COLUMNS} FROM identity.users WHERE username = %s",
                (username,),
            )
            row = cur.fetchone()
        return _row_to_user(row) if row is not None else None

    def get_by_id(self, user_id: int) -> User | None:
        with self._conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                f"SELECT {_USER_COLUMNS} FROM identity.users WHERE id = %s",
                (user_id,),
            )
            row = cur.fetchone()
        return _row_to_user(row) if row is not None else None


class PostgresSessionRepository:
    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    def save(self, session: Session) -> None:
        self._conn.execute(
            """
            INSERT INTO identity.sessions
                (token_hash, user_id, created_at, expires_at, revoked_at)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (
                session.token_hash,
                session.user_id,
                session.created_at,
                session.expires_at,
                session.revoked_at,
            ),
        )

    def get_by_token_hash(self, token_hash: str) -> Session | None:
        with self._conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT token_hash, user_id, created_at, expires_at, revoked_at
                FROM identity.sessions
                WHERE token_hash = %s
                """,
                (token_hash,),
            )
            row = cur.fetchone()
        if row is None:
            return None
        return Session(
            token_hash=row["token_hash"],
            user_id=row["user_id"],
            created_at=row["created_at"],
            expires_at=row["expires_at"],
            revoked_at=row["revoked_at"],
        )

    def revoke(self, token_hash: str, revoked_at: datetime) -> None:
        self._conn.execute(
            """
            UPDATE identity.sessions
            SET revoked_at = %s
            WHERE token_hash = %s AND revoked_at IS NULL
            """,
            (revoked_at, token_hash),
        )
