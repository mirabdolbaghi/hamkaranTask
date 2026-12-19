from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from erp.application.identity.service import AuthService
from erp.application.reporting.overview import GetBranchOverview
from erp.domain.identity.models import Role, User
from erp.infrastructure.config import Settings
from erp.presentation.api.app import create_app
from erp.presentation.api.dependencies import (
    get_auth_service,
    get_branch_overview_use_case,
    get_settings,
)
from tests.support import (
    ISFAHAN,
    NOW,
    PASSWORD,
    TEHRAN,
    FakeBranchOverviewRepository,
    FakeTokenManager,
    InMemorySessionRepository,
    InMemoryUserRepository,
    PlainPasswordHasher,
    make_user,
)


@pytest.fixture
def sales_expert() -> User:
    return make_user(
        1,
        "user1",
        role=Role.SALES_EXPERT,
        branch=TEHRAN,
        display_name="Sales Tehran",
    )


@pytest.fixture
def analyst() -> User:
    return make_user(
        2,
        "user2",
        role=Role.ANALYST,
        branch=TEHRAN,
        display_name="Analyst Tehran",
    )


@pytest.fixture
def isfahan_expert() -> User:
    return make_user(
        3,
        "user3",
        role=Role.SALES_EXPERT,
        branch=ISFAHAN,
        display_name="Sales Isfahan",
    )


@pytest.fixture
def inactive_user() -> User:
    return make_user(
        4,
        "disabled",
        role=Role.ANALYST,
        branch=TEHRAN,
        display_name="Disabled Analyst",
        is_active=False,
    )


@pytest.fixture
def users_repo(
    sales_expert: User,
    analyst: User,
    isfahan_expert: User,
    inactive_user: User,
) -> InMemoryUserRepository:
    return InMemoryUserRepository.from_users(
        sales_expert, analyst, isfahan_expert, inactive_user
    )


@pytest.fixture
def sessions_repo() -> InMemorySessionRepository:
    return InMemorySessionRepository()


@pytest.fixture
def token_manager() -> FakeTokenManager:
    return FakeTokenManager()


@pytest.fixture
def password_hasher() -> PlainPasswordHasher:
    return PlainPasswordHasher()


@pytest.fixture
def auth_service(
    users_repo: InMemoryUserRepository,
    sessions_repo: InMemorySessionRepository,
    password_hasher: PlainPasswordHasher,
    token_manager: FakeTokenManager,
) -> AuthService:
    return AuthService(
        users=users_repo,
        sessions=sessions_repo,
        password_hasher=password_hasher,
        token_manager=token_manager,
        clock=lambda: NOW,
        session_ttl=timedelta(hours=12),
    )


@pytest.fixture
def api_settings() -> Settings:
    return Settings(
        database_url="postgresql://unused",
        session_cookie_name="erp_session",
        session_ttl_hours=12,
        cookie_secure=False,
    )


@pytest.fixture
def overview_repo() -> FakeBranchOverviewRepository:
    return FakeBranchOverviewRepository()


@pytest.fixture
def api_app(
    api_settings: Settings,
    auth_service: AuthService,
    overview_repo: FakeBranchOverviewRepository,
):
    application = create_app()
    application.dependency_overrides[get_settings] = lambda: api_settings
    application.dependency_overrides[get_auth_service] = lambda: auth_service
    application.dependency_overrides[get_branch_overview_use_case] = (
        lambda: GetBranchOverview(overview_repo)
    )
    return application


@pytest.fixture
def api_client(api_app):
    with TestClient(api_app) as client:
        yield client
