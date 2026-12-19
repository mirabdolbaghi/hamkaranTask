from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from erp.domain.identity.errors import AccountInactive, InvalidCredentials, InvalidSession
from erp.domain.identity.models import Session, User

from .ports import PasswordHasher, SessionRepository, TokenManager, UserRepository


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True, slots=True)
class AuthResult:
    token: str
    user: User


class AuthService:
    """Login, session validation and logout use cases."""

    def __init__(
        self,
        users: UserRepository,
        sessions: SessionRepository,
        password_hasher: PasswordHasher,
        token_manager: TokenManager,
        clock: Callable[[], datetime] = utcnow,
        session_ttl: timedelta = timedelta(hours=12),
    ) -> None:
        self._users = users
        self._sessions = sessions
        self._password_hasher = password_hasher
        self._tokens = token_manager
        self._clock = clock
        self._session_ttl = session_ttl

    def login(self, username: str, password: str) -> AuthResult:
        normalized = username.strip().lower()
        user = self._users.get_by_username(normalized) if normalized else None
        if user is None or not self._password_hasher.verify(password, user.password_hash):
            raise InvalidCredentials()
        if not user.is_active:
            raise AccountInactive()

        now = self._clock()
        token = self._tokens.generate()
        session = Session(
            token_hash=self._tokens.digest(token),
            user_id=user.id,
            created_at=now,
            expires_at=now + self._session_ttl,
        )
        self._sessions.save(session)
        return AuthResult(token=token, user=user)

    def authenticate(self, token: str | None) -> User:
        if not token:
            raise InvalidSession()
        session = self._sessions.get_by_token_hash(self._tokens.digest(token))
        if session is None or not session.is_valid(self._clock()):
            raise InvalidSession()
        user = self._users.get_by_id(session.user_id)
        if user is None or not user.is_active:
            raise InvalidSession()
        return user

    def logout(self, token: str | None) -> None:
        if not token:
            return
        self._sessions.revoke(self._tokens.digest(token), self._clock())
