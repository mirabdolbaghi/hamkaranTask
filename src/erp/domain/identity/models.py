from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class Role(StrEnum):
    SALES_EXPERT = "sales_expert"
    ANALYST = "analyst"
    MANAGER = "manager"

    @property
    def label(self) -> str:
        return _ROLE_LABELS[self]


_ROLE_LABELS: dict[Role, str] = {
    Role.SALES_EXPERT: "کارشناس فروش",
    Role.ANALYST: "تحلیلگر",
    Role.MANAGER: "مدیر",
}


class Permission(StrEnum):
    VIEW_REPORTS = "reports:read"
    MANAGE_PROFORMAS = "proformas:manage"
    MANAGE_AGENT_PROMPT = "agent_prompt:manage"


_ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.SALES_EXPERT: frozenset({Permission.VIEW_REPORTS, Permission.MANAGE_PROFORMAS}),
    Role.ANALYST: frozenset({Permission.VIEW_REPORTS}),
    Role.MANAGER: frozenset(
        {
            Permission.VIEW_REPORTS,
            Permission.MANAGE_PROFORMAS,
            Permission.MANAGE_AGENT_PROMPT,
        }
    ),
}


@dataclass(frozen=True, slots=True)
class User:
    """An authenticated employee. Every user belongs to exactly one branch."""

    id: int
    username: str
    password_hash: str
    role: Role
    branch: str
    display_name: str
    is_active: bool = True

    @property
    def permissions(self) -> frozenset[Permission]:
        if not self.is_active:
            return frozenset()
        return _ROLE_PERMISSIONS.get(self.role, frozenset())

    def has_permission(self, permission: Permission) -> bool:
        return self.is_active and permission in self.permissions

    def can_access_branch(self, branch: str) -> bool:
        """Branch isolation rule: users only see their own branch's data."""
        return self.is_active and self.branch == branch


@dataclass(slots=True)
class Session:
    """A server-side login session. Only the hash of the token is stored."""

    token_hash: str
    user_id: int
    created_at: datetime
    expires_at: datetime
    revoked_at: datetime | None = None

    def is_valid(self, now: datetime) -> bool:
        return self.revoked_at is None and now < self.expires_at

    def revoke(self, now: datetime) -> None:
        if self.revoked_at is None:
            self.revoked_at = now
