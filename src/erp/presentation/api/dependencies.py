from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta
from functools import lru_cache

import psycopg
from fastapi import Depends, Request

from erp.application.agent.dto import ChatModel
from erp.application.agent.prompt import GetAgentPrompt, UpdateAgentPrompt
from erp.application.agent.service import RunAssistantAgent
from erp.application.agent.tools import AssistantToolkit
from erp.application.identity.service import AuthService
from erp.application.knowledge.dto import TextEmbedder
from erp.application.knowledge.service import AskKnowledgeBase
from erp.domain.identity.models import User
from erp.infrastructure.agent.llm import create_chat_model
from erp.infrastructure.config import Settings, get_settings
from erp.infrastructure.db.agent import PostgresAgentPromptRepository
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


@lru_cache(maxsize=8)
def _cached_chat_model(settings: Settings) -> ChatModel:
    return create_chat_model(settings)


def get_chat_model(settings: Settings = Depends(get_settings)) -> ChatModel:
    return _cached_chat_model(settings)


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


def get_assistant_agent_use_case(
    conn: psycopg.Connection = Depends(get_db_connection),
    settings: Settings = Depends(get_settings),
    embedder: TextEmbedder = Depends(get_text_embedder),
    chat_model: ChatModel = Depends(get_chat_model),
    user: User = Depends(get_current_user),
    reporting_repository: PostgresReportingRepository = Depends(
        get_reporting_repository
    ),
) -> RunAssistantAgent:
    toolkit = AssistantToolkit(
        user,
        ask_knowledge=AskKnowledgeBase(
            PostgresKnowledgeRepository(conn), embedder
        ),
        reporting_repository=reporting_repository,
        invoicing_repository=PostgresInvoiceRepository(conn),
    )
    return RunAssistantAgent(
        chat_model,
        toolkit,
        max_tool_rounds=settings.llm_max_tool_rounds,
        agent_prompt_repository=PostgresAgentPromptRepository(conn),
    )


def get_agent_prompt_reader(
    conn: psycopg.Connection = Depends(get_db_connection),
) -> GetAgentPrompt:
    return GetAgentPrompt(PostgresAgentPromptRepository(conn))


def get_agent_prompt_updater(
    conn: psycopg.Connection = Depends(get_db_connection),
) -> UpdateAgentPrompt:
    return UpdateAgentPrompt(PostgresAgentPromptRepository(conn))
