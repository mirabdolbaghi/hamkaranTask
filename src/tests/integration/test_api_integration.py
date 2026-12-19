from __future__ import annotations

import hashlib

import psycopg
from fastapi.testclient import TestClient

from erp.infrastructure.identity.security import SecretsTokenManager
from tests.support import (
    ISFAHAN,
    MSG_ACCOUNT_INACTIVE,
    MSG_INVALID_CREDENTIALS,
    MSG_INVALID_SESSION,
    TEHRAN,
)


def _session_rows(db_conn: psycopg.Connection) -> list[dict]:
    return db_conn.execute(
        """
        SELECT token_hash, user_id, created_at, expires_at, revoked_at
        FROM identity.sessions
        ORDER BY created_at
        """
    ).fetchall()


def test_login_overview_logout_flow_for_sales_expert(
    api_app,
    api_client: TestClient,
    db_conn: psycopg.Connection,
) -> None:
    login = api_client.post(
        "/api/auth/login", json={"username": "user1", "password": "demo1-erp"}
    )

    assert login.status_code == 200
    assert login.json() == {
        "id": 1,
        "username": "user1",
        "display_name": "کارشناس فروش تهران",
        "role": "sales_expert",
        "role_label": "کارشناس فروش",
        "branch": TEHRAN,
        "permissions": ["proformas:manage", "reports:read"],
    }
    cookie_header = login.headers["set-cookie"]
    assert "HttpOnly" in cookie_header
    assert "SameSite=lax" in cookie_header
    assert "Max-Age=43200" in cookie_header
    assert "Path=/" in cookie_header

    raw_token = api_client.cookies.get("erp_session")
    assert raw_token is not None and len(raw_token) >= 40
    token_hash = SecretsTokenManager().digest(raw_token)
    assert token_hash == hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

    sessions = _session_rows(db_conn)
    assert len(sessions) == 1
    assert sessions[0]["token_hash"] == token_hash
    assert sessions[0]["token_hash"] != raw_token
    assert sessions[0]["user_id"] == 1
    assert sessions[0]["revoked_at"] is None

    me = api_client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json() == login.json()

    overview = api_client.get("/api/overview", params={"branch": ISFAHAN})
    assert overview.status_code == 200
    assert overview.json() == {
        "branch": TEHRAN,
        "customers_count": 75,
        "posted_invoices_count": 1388,
        "active_services_count": 7,
        "net_sales_rial": 581_875_924_000,
    }

    logout = api_client.post("/api/auth/logout")
    assert logout.status_code == 204
    assert "Max-Age=0" in logout.headers["set-cookie"]
    sessions = _session_rows(db_conn)
    assert len(sessions) == 1
    assert sessions[0]["revoked_at"] is not None

    stale = TestClient(api_app)
    stale.cookies.set("erp_session", raw_token)
    stale_response = stale.get("/api/auth/me")
    stale.close()
    assert stale_response.status_code == 401
    assert stale_response.json() == {"detail": MSG_INVALID_SESSION}


def test_analyst_permissions_and_overview(api_client: TestClient) -> None:
    login = api_client.post(
        "/api/auth/login", json={"username": "user2", "password": "demo2-erp"}
    )

    assert login.status_code == 200
    body = login.json()
    assert body["role"] == "analyst"
    assert body["role_label"] == "تحلیلگر"
    assert body["branch"] == TEHRAN
    assert body["permissions"] == ["reports:read"]

    overview = api_client.get("/api/overview")
    assert overview.status_code == 200
    assert overview.json()["branch"] == TEHRAN
    assert overview.json()["posted_invoices_count"] == 1388


def test_isfahan_expert_is_scoped_to_isfahan(api_client: TestClient) -> None:
    login = api_client.post(
        "/api/auth/login", json={"username": "user3", "password": "demo3-erp"}
    )

    assert login.status_code == 200
    assert login.json()["branch"] == ISFAHAN
    assert login.json()["permissions"] == ["proformas:manage", "reports:read"]

    overview = api_client.get("/api/overview", params={"branch": TEHRAN})
    assert overview.status_code == 200
    assert overview.json() == {
        "branch": ISFAHAN,
        "customers_count": 75,
        "posted_invoices_count": 1432,
        "active_services_count": 7,
        "net_sales_rial": 579_174_889_000,
    }


def test_login_trims_and_lowercases_username(api_client: TestClient) -> None:
    response = api_client.post(
        "/api/auth/login", json={"username": "  USER1  ", "password": "demo1-erp"}
    )

    assert response.status_code == 200
    assert response.json()["username"] == "user1"


def test_bad_credentials_create_no_session(
    api_client: TestClient,
    db_conn: psycopg.Connection,
) -> None:
    wrong_password = api_client.post(
        "/api/auth/login", json={"username": "user1", "password": "wrong"}
    )
    assert wrong_password.status_code == 401
    assert wrong_password.json() == {"detail": MSG_INVALID_CREDENTIALS}
    assert "set-cookie" not in wrong_password.headers

    unknown_user = api_client.post(
        "/api/auth/login", json={"username": "ghost", "password": "demo1-erp"}
    )
    assert unknown_user.status_code == 401
    assert unknown_user.json() == {"detail": MSG_INVALID_CREDENTIALS}

    assert _session_rows(db_conn) == []


def test_anonymous_requests_are_rejected(
    api_app,
    db_conn: psycopg.Connection,
) -> None:
    with TestClient(api_app) as client:
        for path in ("/api/auth/me", "/api/overview"):
            response = client.get(path)
            assert response.status_code == 401
            assert response.json() == {"detail": MSG_INVALID_SESSION}

        client.cookies.set("erp_session", "unknown-session-token")
        response = client.get("/api/auth/me")
        assert response.status_code == 401
        assert response.json() == {"detail": MSG_INVALID_SESSION}

    assert _session_rows(db_conn) == []


def test_health_endpoint_reports_healthy_database(api_client: TestClient) -> None:
    response = api_client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_deactivated_user_loses_access_and_cannot_log_in(
    api_client: TestClient,
    db_conn: psycopg.Connection,
) -> None:
    login = api_client.post(
        "/api/auth/login", json={"username": "user3", "password": "demo3-erp"}
    )
    assert login.status_code == 200

    db_conn.execute("UPDATE identity.users SET is_active = false WHERE id = 3")

    assert api_client.get("/api/auth/me").status_code == 401
    assert api_client.get("/api/overview").status_code == 401

    relogin = api_client.post(
        "/api/auth/login", json={"username": "user3", "password": "demo3-erp"}
    )
    assert relogin.status_code == 403
    assert relogin.json() == {"detail": MSG_ACCOUNT_INACTIVE}


def test_expired_session_is_rejected(
    api_client: TestClient,
    db_conn: psycopg.Connection,
) -> None:
    login = api_client.post(
        "/api/auth/login", json={"username": "user1", "password": "demo1-erp"}
    )
    assert login.status_code == 200

    db_conn.execute(
        "UPDATE identity.sessions SET expires_at = now() - interval '1 minute'"
    )

    response = api_client.get("/api/auth/me")
    assert response.status_code == 401
    assert response.json() == {"detail": MSG_INVALID_SESSION}
