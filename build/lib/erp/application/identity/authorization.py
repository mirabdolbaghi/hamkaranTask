"""Application-level authorization policy."""

from __future__ import annotations

from erp.domain.identity.errors import PermissionDenied
from erp.domain.identity.models import Permission, User


def ensure_permission(user: User, permission: Permission) -> None:
    if not user.has_permission(permission):
        raise PermissionDenied(permission)
