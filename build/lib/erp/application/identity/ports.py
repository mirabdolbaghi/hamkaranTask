from __future__ import annotations

from datetime import datetime
from typing import Protocol

from erp.domain.identity.models import Session, User


class UserRepository(Protocol):
    def get_by_username(self, username: str) -> User | None: ...

    def get_by_id(self, user_id: int) -> User | None: ...


class SessionRepository(Protocol):
    def save(self, session: Session) -> None: ...

    def get_by_token_hash(self, token_hash: str) -> Session | None: ...

    def revoke(self, token_hash: str, revoked_at: datetime) -> None: ...


class PasswordHasher(Protocol):
    def hash(self, password: str) -> str: ...

    def verify(self, password: str, password_hash: str) -> bool: ...


class TokenManager(Protocol):
    """Generates opaque access tokens and one-way digests for storage."""

    def generate(self) -> str: ...

    def digest(self, token: str) -> str: ...
