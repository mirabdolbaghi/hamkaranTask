from __future__ import annotations

from .models import Permission


class IdentityError(Exception):
    """Base class for identity domain errors."""


class InvalidCredentials(IdentityError):
    """Username/password pair did not match an account."""


class AccountInactive(IdentityError):
    """The account exists but has been disabled."""


class InvalidSession(IdentityError):
    """Session token is missing, expired, revoked or unknown."""


class PermissionDenied(IdentityError):
    """The user's role does not allow the requested operation."""

    def __init__(self, permission: Permission) -> None:
        self.permission = permission
        super().__init__(f"permission denied: {permission.value}")
