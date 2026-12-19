from __future__ import annotations

from fastapi.testclient import TestClient

from erp.presentation.api.dependencies import get_current_user
from tests.support import (
    ISFAHAN,
    MSG_INVALID_SESSION,
    MSG_PERMISSION_DENIED,
    PASSWORD,
    TEHRAN,
    FakeBranchOverviewRepository,
    InMemoryUserRepository,
)


def test_overview_requires_authentication(api_client: TestClient) -> None:
    response = api_client.get("/api/overview")

    assert response.status_code == 401
    assert response.json() == {"detail": MSG_INVALID_SESSION}


def test_overview_returns_own_branch_and_ignores_client_branch(
    api_client: TestClient,
    overview_repo: FakeBranchOverviewRepository,
) -> None:
    login = api_client.post(
        "/api/auth/login", json={"username": "user1", "password": PASSWORD}
    )
    assert login.status_code == 200

    response = api_client.get("/api/overview", params={"branch": ISFAHAN})

    assert response.status_code == 200
    assert response.json() == {
        "branch": TEHRAN,
        "customers_count": 75,
        "posted_invoices_count": 1388,
        "active_services_count": 7,
        "net_sales_rial": 581_875_924_000,
    }
    assert overview_repo.requested_branches == [TEHRAN]


def test_overview_uses_isfahan_branch_for_user3(
    api_client: TestClient,
    overview_repo: FakeBranchOverviewRepository,
) -> None:
    api_client.post("/api/auth/login", json={"username": "user3", "password": PASSWORD})

    response = api_client.get("/api/overview")

    assert response.status_code == 200
    assert response.json()["branch"] == ISFAHAN
    assert response.json()["posted_invoices_count"] == 1432
    assert response.json()["net_sales_rial"] == 579_174_889_000
    assert overview_repo.requested_branches == [ISFAHAN]


def test_analyst_can_read_overview(api_client: TestClient) -> None:
    api_client.post("/api/auth/login", json={"username": "user2", "password": PASSWORD})

    response = api_client.get("/api/overview")

    assert response.status_code == 200
    assert response.json()["branch"] == TEHRAN


def test_overview_returns_403_when_user_lacks_permission(
    api_app,
    inactive_user,
    overview_repo: FakeBranchOverviewRepository,
) -> None:
    api_app.dependency_overrides[get_current_user] = lambda: inactive_user

    with TestClient(api_app) as client:
        response = client.get("/api/overview")

    assert response.status_code == 403
    assert response.json() == {"detail": MSG_PERMISSION_DENIED}
    assert overview_repo.requested_branches == []
