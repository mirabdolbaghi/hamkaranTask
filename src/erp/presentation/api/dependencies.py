from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta

import psycopg
from fastapi import Depends, Request

from erp.application.identity.service import AuthService
from erp.application.reporting.overview import GetBranchOverview
from erp.domain.identity.models import User
from erp.infrastructure.config import Settings, get_settings
from erp.infrastructure.db.connection import get_connection
from erp.infrastructure.db.reporting import PostgresBranchOverviewRepository
from erp.infrastructure.identity.repositories import (
    PostgresSessionRepository,
    PostgresUserRepository,
)
from erp.infrastructure.identity.security import (
    ScryptPasswordHasher,
    SecretsTokenManager,
)

_PASSWORD_HASHER = ScryptPasswordHasher()
_TOKEN_MANAGER = SecretsTokenManager()


def get_db_connection() -> Iterator[psycopg.Connection]:
    with get_connection() as conn:
        yield conn


def get_auth_service(
    conn: psycopg.Connection = Depends(get_db_connection),
    settings: Settings = Depends(get_settings),
) -> AuthService:
    return AuthService(
        users=PostgresUserRepository(conn),
        sessions=PostgresSessionRepository(conn),
        password_hasher=_PASSWORD_HASHER,
        token_manager=_TOKEN_MANAGER,
        session_ttl=timedelta(hours=settings.session_ttl_hours),
    )


def get_current_user(
    request: Request,
    auth: AuthService = Depends(get_auth_service),
    settings: Settings = Depends(get_settings),
) -> User:
    token = request.cookies.get(settings.session_cookie_name)
    return auth.authenticate(token)


def get_branch_overview_use_case(
    conn: psycopg.Connection = Depends(get_db_connection),
) -> GetBranchOverview:
    return GetBranchOverview(PostgresBranchOverviewRepository(conn))
