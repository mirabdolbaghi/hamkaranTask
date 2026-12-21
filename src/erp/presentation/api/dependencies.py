from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta
from functools import lru_cache

import psycopg
from fastapi import Depends, Request

from erp.application.identity.service import AuthService
from erp.application.invoicing.service import CreateInvoice
from erp.application.knowledge.dto import TextEmbedder
from erp.application.knowledge.service import AskKnowledgeBase, GetKnowledgeStatus
from erp.application.reporting.overview import GetBranchOverview
from erp.domain.identity.models import User
from erp.infrastructure.config import Settings, get_settings
from erp.infrastructure.db.connection import get_connection
from erp.infrastructure.db.invoicing import PostgresInvoiceRepository
from erp.infrastructure.db.knowledge import PostgresKnowledgeRepository
from erp.infrastructure.db.reporting import PostgresReportingRepository
from erp.infrastructure.identity.repositories import (
    PostgresSessionRepository,
    PostgresUserRepository,
)
from erp.infrastructure.identity.security import (
    ScryptPasswordHasher,
    SecretsTokenManager,
)
from erp.infrastructure.knowledge.embedding import create_text_embedder

_PASSWORD_HASHER = ScryptPasswordHasher()
_TOKEN_MANAGER = SecretsTokenManager()


@lru_cache(maxsize=8)
def _cached_text_embedder(settings: Settings) -> TextEmbedder:
    return create_text_embedder(settings)


def get_text_embedder(settings: Settings = Depends(get_settings)) -> TextEmbedder:
    return _cached_text_embedder(settings)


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


def get_reporting_repository(
    conn: psycopg.Connection = Depends(get_db_connection),
    user: User = Depends(get_current_user),
) -> PostgresReportingRepository:
    return PostgresReportingRepository(conn, default_branch=user.branch)


def get_branch_overview_use_case(
    repository: PostgresReportingRepository = Depends(get_reporting_repository),
) -> GetBranchOverview:
    return GetBranchOverview(repository)


def get_create_invoice_use_case(
    conn: psycopg.Connection = Depends(get_db_connection),
) -> CreateInvoice:
    return CreateInvoice(PostgresInvoiceRepository(conn))


def get_ask_knowledge_use_case(
    conn: psycopg.Connection = Depends(get_db_connection),
    embedder: TextEmbedder = Depends(get_text_embedder),
) -> AskKnowledgeBase:
    return AskKnowledgeBase(PostgresKnowledgeRepository(conn), embedder)


def get_knowledge_status_use_case(
    conn: psycopg.Connection = Depends(get_db_connection),
    embedder: TextEmbedder = Depends(get_text_embedder),
) -> GetKnowledgeStatus:
    return GetKnowledgeStatus(PostgresKnowledgeRepository(conn), embedder)
