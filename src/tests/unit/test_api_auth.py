from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from erp.application.identity.service import AuthService
from erp.infrastructure.config import Settings
from erp.presentation.api.app import create_app
from erp.presentation.api.dependencies import get_auth_service, get_settings
from tests.support import (
    MSG_ACCOUNT_INACTIVE,
    MSG_INVALID_CREDENTIALS,
    MSG_INVALID_SESSION,
    NOW,
    PASSWORD,
    TEHRAN,
    FakeTokenManager,
    InMemorySessionRepository,
    PlainPasswordHasher,
)


def test_login_returns_user_and_sets_http_only_session_cookie(
    api_client: TestClient,
    sessions_repo: InMemorySessionRepository,
    sales_expert,
) -> None:
    response = api_client.post(
        "/api/auth/login", json={"username": "user1", "password": PASSWORD}
    )

    assert response.status_code == 200
    assert response.json() == {
        "id": sales_expert.id,
        "username": "user1",
        "display_name": sales_expert.display_name,
        "role": "sales_expert",
        "role_label": "کارشناس فروش",
        "branch": TEHRAN,
        "permissions": ["proformas:manage", "reports:read"],
    }
    cookie_header = response.headers["set-cookie"]
    assert cookie_header.startswith("erp_session=token-1;")
    assert "HttpOnly" in cookie_header
    assert "SameSite=lax" in cookie_header
    assert "Max-Age=43200" in cookie_header
    assert "Path=/" in cookie_header
    assert "Secure" not in cookie_header
    assert api_client.cookies.get("erp_session") == "token-1"
    assert sessions_repo.save_calls == 1


def test_login_normalizes_username(api_client: TestClient, users_repo) -> None:
    response = api_client.post(
        "/api/auth/login", json={"username": "  USER1 ", "password": PASSWORD}
    )

    assert response.status_code == 200
    assert response.json()["username"] == "user1"
    assert users_repo.username_queries[-1] == "user1"


def test_login_rejects_wrong_password_without_cookie(
    api_client: TestClient,
    sessions_repo: InMemorySessionRepository,
) -> None:
    response = api_client.post(
        "/api/auth/login", json={"username": "user1", "password": "wrong"}
    )

    assert response.status_code == 401
    assert response.json() == {"detail": MSG_INVALID_CREDENTIALS}
    assert "set-cookie" not in response.headers
    assert sessions_repo.save_calls == 0


def test_login_rejects_unknown_user_without_setting_cookie(api_client: TestClient) -> None:
    response = api_client.post(
        "/api/auth/login", json={"username": "nobody", "password": PASSWORD}
    )

    assert response.status_code == 401
    assert response.json() == {"detail": MSG_INVALID_CREDENTIALS}
    assert "set-cookie" not in response.headers


def test_login_rejects_inactive_account(
    api_client: TestClient,
    sessions_repo: InMemorySessionRepository,
) -> None:
    response = api_client.post(
        "/api/auth/login", json={"username": "disabled", "password": PASSWORD}
    )

    assert response.status_code == 403
    assert response.json() == {"detail": MSG_ACCOUNT_INACTIVE}
    assert "set-cookie" not in response.headers
    assert sessions_repo.save_calls == 0


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"username": "", "password": "x"},
        {"username": "user1", "password": ""},
        {"username": "user1"},
        {"password": "x"},
    ],
)
def test_login_validates_request_body(api_client: TestClient, payload: dict) -> None:
    response = api_client.post("/api/auth/login", json=payload)

    assert response.status_code == 422


def test_me_requires_authentication(api_client: TestClient) -> None:
    response = api_client.get("/api/auth/me")

    assert response.status_code == 401
    assert response.json() == {"detail": MSG_INVALID_SESSION}


def test_me_returns_current_user_after_login(api_client: TestClient) -> None:
    login = api_client.post(
        "/api/auth/login", json={"username": "user2", "password": PASSWORD}
    )
    assert login.status_code == 200

    response = api_client.get("/api/auth/me")

    assert response.status_code == 200
    assert response.json() == login.json()
    assert response.json()["role"] == "analyst"
    assert response.json()["permissions"] == ["reports:read"]


def test_me_rejects_unknown_cookie(api_client: TestClient) -> None:
    api_client.cookies.set("erp_session", "not-a-real-token")

    response = api_client.get("/api/auth/me")

    assert response.status_code == 401
    assert response.json() == {"detail": MSG_INVALID_SESSION}


def test_logout_revokes_session_and_clears_cookie(
    api_client: TestClient,
    api_app,
    sessions_repo: InMemorySessionRepository,
) -> None:
    api_client.post("/api/auth/login", json={"username": "user1", "password": PASSWORD})
    token = api_client.cookies.get("erp_session")
    assert token == "token-1"

    response = api_client.post("/api/auth/logout")

    assert response.status_code == 204
    assert response.content == b""
    set_cookie = response.headers["set-cookie"]
    assert "erp_session=" in set_cookie
    assert "Max-Age=0" in set_cookie
    assert "Path=/" in set_cookie
    session = sessions_repo.sessions["sha256:token-1"]
    assert session.revoked_at == NOW
    assert sessions_repo.revoke_calls == [("sha256:token-1", NOW)]

    stale = TestClient(api_app)
    stale.cookies.set("erp_session", token)
    stale_response = stale.get("/api/auth/me")
    stale.close()
    assert stale_response.status_code == 401
    assert stale_response.json() == {"detail": MSG_INVALID_SESSION}


def test_logout_without_session_is_idempotent(
    api_client: TestClient,
    sessions_repo: InMemorySessionRepository,
) -> None:
    response = api_client.post("/api/auth/logout")

    assert response.status_code == 204
    assert sessions_repo.revoke_calls == []


def test_health_reports_ok_and_security_headers(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("erp.presentation.api.app.check_connection", lambda: None)

    response = api_client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"


def test_health_returns_503_when_database_is_unavailable(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail() -> None:
        raise RuntimeError("database down")

    monkeypatch.setattr("erp.presentation.api.app.check_connection", fail)

    response = api_client.get("/health")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "unavailable"}


def test_cookie_name_ttl_and_secure_flag_come_from_settings(
    api_settings: Settings,
    users_repo,
) -> None:
    custom_settings = Settings(
        database_url=api_settings.database_url,
        session_cookie_name="custom_session",
        session_ttl_hours=2,
        cookie_secure=True,
    )
    sessions = InMemorySessionRepository()
    auth = AuthService(
        users=users_repo,
        sessions=sessions,
        password_hasher=PlainPasswordHasher(),
        token_manager=FakeTokenManager(),
        clock=lambda: NOW,
        session_ttl=timedelta(hours=2),
    )
    application = create_app()
    application.dependency_overrides[get_settings] = lambda: custom_settings
    application.dependency_overrides[get_auth_service] = lambda: auth

    with TestClient(application) as client:
        response = client.post(
            "/api/auth/login", json={"username": "user1", "password": PASSWORD}
        )

    cookie_header = response.headers["set-cookie"]
    assert cookie_header.startswith("custom_session=token-1;")
    assert "Max-Age=7200" in cookie_header
    assert "Secure" in cookie_header
