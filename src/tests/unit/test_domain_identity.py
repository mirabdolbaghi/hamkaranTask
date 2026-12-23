from __future__ import annotations

from datetime import timedelta

import pytest

from erp.application.identity.authorization import ensure_permission
from erp.domain.identity.errors import PermissionDenied
from erp.domain.identity.models import Permission, Role, Session
from tests.support import ISFAHAN, NOW, TEHRAN, make_user


def test_sales_expert_permissions() -> None:
    user = make_user(role=Role.SALES_EXPERT)
    assert user.permissions == frozenset(
        {Permission.VIEW_REPORTS, Permission.MANAGE_PROFORMAS}
    )
    assert user.has_permission(Permission.VIEW_REPORTS)
    assert user.has_permission(Permission.MANAGE_PROFORMAS)


def test_analyst_has_report_access_only() -> None:
    user = make_user(role=Role.ANALYST)
    assert user.permissions == frozenset({Permission.VIEW_REPORTS})
    assert user.has_permission(Permission.VIEW_REPORTS)
    assert not user.has_permission(Permission.MANAGE_PROFORMAS)
    assert not user.has_permission(Permission.MANAGE_AGENT_PROMPT)


def test_manager_can_manage_proformas_and_agent_prompt() -> None:
    user = make_user(role=Role.MANAGER)
    assert user.permissions == frozenset(
        {
            Permission.VIEW_REPORTS,
            Permission.MANAGE_PROFORMAS,
            Permission.MANAGE_AGENT_PROMPT,
        }
    )
    assert user.has_permission(Permission.MANAGE_AGENT_PROMPT)
    assert user.has_permission(Permission.MANAGE_PROFORMAS)
    assert user.has_permission(Permission.VIEW_REPORTS)


def test_sales_expert_cannot_manage_agent_prompt() -> None:
    user = make_user(role=Role.SALES_EXPERT)
    assert not user.has_permission(Permission.MANAGE_AGENT_PROMPT)


def test_inactive_user_has_no_permissions_or_branch_access() -> None:
    user = make_user(is_active=False)
    assert user.permissions == frozenset()
    assert not user.has_permission(Permission.VIEW_REPORTS)
    assert not user.has_permission(Permission.MANAGE_PROFORMAS)
    assert not user.has_permission(Permission.MANAGE_AGENT_PROMPT)
    assert not user.can_access_branch(TEHRAN)


def test_branch_isolation_only_allows_own_branch() -> None:
    user = make_user(branch=TEHRAN)
    assert user.can_access_branch(TEHRAN)
    assert not user.can_access_branch(ISFAHAN)
    assert not user.can_access_branch("")


def test_role_values_and_labels() -> None:
    assert Role.SALES_EXPERT.value == "sales_expert"
    assert Role.ANALYST.value == "analyst"
    assert Role.MANAGER.value == "manager"
    assert Role.SALES_EXPERT.label == "کارشناس فروش"
    assert Role.ANALYST.label == "تحلیلگر"
    assert Role.MANAGER.label == "مدیر"


def test_ensure_permission_allows_granted_permission() -> None:
    ensure_permission(make_user(role=Role.ANALYST), Permission.VIEW_REPORTS)


def test_permission_denied_carries_denied_permission() -> None:
    user = make_user(role=Role.ANALYST)
    with pytest.raises(PermissionDenied) as excinfo:
        ensure_permission(user, Permission.MANAGE_PROFORMAS)
    assert excinfo.value.permission is Permission.MANAGE_PROFORMAS
    assert "proformas:manage" in str(excinfo.value)


def test_ensure_permission_denies_inactive_user() -> None:
    user = make_user(role=Role.SALES_EXPERT, is_active=False)
    with pytest.raises(PermissionDenied):
        ensure_permission(user, Permission.VIEW_REPORTS)


def test_session_is_valid_until_expiry() -> None:
    session = Session("hash", 1, NOW, NOW + timedelta(hours=1))
    assert session.is_valid(NOW)
    assert session.is_valid(NOW + timedelta(minutes=59))
    assert not session.is_valid(NOW + timedelta(hours=1))
    assert not session.is_valid(NOW + timedelta(hours=2))


def test_revoked_session_is_invalid_and_revoke_is_idempotent() -> None:
    session = Session("hash", 1, NOW, NOW + timedelta(hours=1))
    revoked_at = NOW + timedelta(minutes=5)
    session.revoke(revoked_at)
    assert session.revoked_at == revoked_at
    assert not session.is_valid(revoked_at)

    session.revoke(NOW + timedelta(minutes=10))
    assert session.revoked_at == revoked_at
