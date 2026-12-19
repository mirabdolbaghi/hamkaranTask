from __future__ import annotations

from datetime import timedelta

import pytest

from erp.application.identity.service import AuthService
from erp.domain.identity.errors import AccountInactive, InvalidCredentials, InvalidSession
from erp.domain.identity.models import Role
from tests.support import (
    NOW,
    PASSWORD,
    TEHRAN,
    FakeTokenManager,
    InMemorySessionRepository,
    InMemoryUserRepository,
    PlainPasswordHasher,
    make_user,
)


def test_login_creates_hashed_session_and_returns_user(
    auth_service: AuthService,
    sessions_repo: InMemorySessionRepository,
    sales_expert,
) -> None:
    result = auth_service.login("user1", PASSWORD)

    assert result.user == sales_expert
    assert result.token == "token-1"
    assert sessions_repo.save_calls == 1
    session = sessions_repo.sessions["sha256:token-1"]
    assert session.token_hash != result.token
    assert "token-1" not in sessions_repo.sessions
    assert session.user_id == sales_expert.id
    assert session.created_at == NOW
    assert session.expires_at == NOW + timedelta(hours=12)
    assert session.revoked_at is None


def test_login_normalizes_username(
    auth_service: AuthService,
    users_repo: InMemoryUserRepository,
    sales_expert,
) -> None:
    result = auth_service.login("  UsEr1  ", PASSWORD)

    assert result.user == sales_expert
    assert users_repo.username_queries == ["user1"]


def test_login_rejects_blank_username_without_repository_lookup(
    auth_service: AuthService,
    users_repo: InMemoryUserRepository,
    sessions_repo: InMemorySessionRepository,
) -> None:
    with pytest.raises(InvalidCredentials):
        auth_service.login("   ", PASSWORD)

    assert users_repo.username_queries == []
    assert sessions_repo.save_calls == 0


def test_login_rejects_unknown_user(
    auth_service: AuthService,
    sessions_repo: InMemorySessionRepository,
) -> None:
    with pytest.raises(InvalidCredentials):
        auth_service.login("nobody", PASSWORD)

    assert sessions_repo.save_calls == 0


def test_login_rejects_wrong_password(
    auth_service: AuthService,
    sessions_repo: InMemorySessionRepository,
) -> None:
    with pytest.raises(InvalidCredentials):
        auth_service.login("user1", "wrong-password")

    assert sessions_repo.save_calls == 0


def test_login_rejects_inactive_account_after_valid_password(
    auth_service: AuthService,
    sessions_repo: InMemorySessionRepository,
) -> None:
    with pytest.raises(AccountInactive):
        auth_service.login("disabled", PASSWORD)

    assert sessions_repo.save_calls == 0


def test_login_hides_inactive_status_when_password_is_wrong(
    auth_service: AuthService,
) -> None:
    with pytest.raises(InvalidCredentials):
        auth_service.login("disabled", "wrong-password")


def test_login_respects_configured_session_ttl(
    users_repo: InMemoryUserRepository,
    sessions_repo: InMemorySessionRepository,
    password_hasher: PlainPasswordHasher,
    token_manager: FakeTokenManager,
) -> None:
    service = AuthService(
        users=users_repo,
        sessions=sessions_repo,
        password_hasher=password_hasher,
        token_manager=token_manager,
        clock=lambda: NOW,
        session_ttl=timedelta(minutes=30),
    )

    service.login("user1", PASSWORD)

    session = sessions_repo.sessions["sha256:token-1"]
    assert session.expires_at == NOW + timedelta(minutes=30)


def test_each_login_issues_a_unique_token(
    auth_service: AuthService,
    sessions_repo: InMemorySessionRepository,
) -> None:
    first = auth_service.login("user1", PASSWORD)
    second = auth_service.login("user1", PASSWORD)

    assert first.token != second.token
    assert set(sessions_repo.sessions) == {"sha256:token-1", "sha256:token-2"}
    assert sessions_repo.save_calls == 2


def test_authenticate_returns_user_for_valid_token(
    auth_service: AuthService,
    sales_expert,
) -> None:
    token = auth_service.login("user1", PASSWORD).token

    assert auth_service.authenticate(token) == sales_expert


@pytest.mark.parametrize("token", [None, "", "unknown-token"])
def test_authenticate_rejects_missing_or_unknown_token(
    auth_service: AuthService,
    token: str | None,
) -> None:
    with pytest.raises(InvalidSession):
        auth_service.authenticate(token)


def test_authenticate_rejects_expired_session(
    users_repo: InMemoryUserRepository,
    sessions_repo: InMemorySessionRepository,
    password_hasher: PlainPasswordHasher,
    token_manager: FakeTokenManager,
) -> None:
    service = AuthService(
        users=users_repo,
        sessions=sessions_repo,
        password_hasher=password_hasher,
        token_manager=token_manager,
        clock=lambda: NOW,
        session_ttl=timedelta(seconds=0),
    )
    token = service.login("user1", PASSWORD).token

    with pytest.raises(InvalidSession):
        service.authenticate(token)


def test_authenticate_rejects_session_of_deactivated_user(
    auth_service: AuthService,
    users_repo: InMemoryUserRepository,
    sales_expert,
) -> None:
    token = auth_service.login("user1", PASSWORD).token
    users_repo.users[sales_expert.id] = make_user(
        sales_expert.id,
        "user1",
        role=Role.SALES_EXPERT,
        branch=TEHRAN,
        is_active=False,
    )

    with pytest.raises(InvalidSession):
        auth_service.authenticate(token)


def test_authenticate_rejects_session_when_user_no_longer_exists(
    auth_service: AuthService,
    users_repo: InMemoryUserRepository,
    sales_expert,
) -> None:
    token = auth_service.login("user1", PASSWORD).token
    users_repo.users.pop(sales_expert.id)

    with pytest.raises(InvalidSession):
        auth_service.authenticate(token)


def test_logout_revokes_session_and_invalidates_token(
    auth_service: AuthService,
    sessions_repo: InMemorySessionRepository,
) -> None:
    token = auth_service.login("user1", PASSWORD).token

    auth_service.logout(token)

    session = sessions_repo.sessions["sha256:token-1"]
    assert session.revoked_at == NOW
    assert sessions_repo.revoke_calls == [("sha256:token-1", NOW)]
    with pytest.raises(InvalidSession):
        auth_service.authenticate(token)


@pytest.mark.parametrize("token", [None, ""])
def test_logout_without_token_is_a_noop(
    auth_service: AuthService,
    sessions_repo: InMemorySessionRepository,
    token: str | None,
) -> None:
    auth_service.logout(token)

    assert sessions_repo.revoke_calls == []


def test_logout_unknown_token_does_not_raise(auth_service: AuthService) -> None:
    auth_service.logout("no-such-token")
