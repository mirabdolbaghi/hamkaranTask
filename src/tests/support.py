"""Shared constants and in-memory test doubles for backend tests."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from erp.application.reporting.dto import BranchOverview
from erp.domain.identity.models import Role, Session, User
from erp.infrastructure.knowledge.embedding import HashTextEmbedder

TEHRAN = "تهران"
ISFAHAN = "اصفهان"

PASSWORD = "secret-pass"
NOW = datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc)
EXPECTED_MIGRATION_VERSIONS = [
    "0001_init_schema",
    "0002_seed_base_data",
    "0003_identity",
    "0004_knowledge_pgvector",
    "0005_net_sales_function",
    "0006_manager_role",
    "0007_agent_prompt",
]

MSG_INVALID_CREDENTIALS = "نام کاربری یا گذرواژه نادرست است."
MSG_ACCOUNT_INACTIVE = "حساب کاربری غیرفعال است."
MSG_INVALID_SESSION = "نشست شما معتبر نیست یا منقضی شده است."
MSG_PERMISSION_DENIED = "شما مجوز انجام این عملیات را ندارید."


def make_user(
    user_id: int = 1,
    username: str = "user1",
    *,
    role: Role = Role.SALES_EXPERT,
    branch: str = TEHRAN,
    display_name: str = "Test User",
    is_active: bool = True,
    password_hash: str | None = None,
) -> User:
    return User(
        id=user_id,
        username=username,
        password_hash=password_hash if password_hash is not None else f"plain:{PASSWORD}",
        role=role,
        branch=branch,
        display_name=display_name,
        is_active=is_active,
    )


class PlainPasswordHasher:
    """Deterministic fake hasher for unit tests."""

    def hash(self, password: str) -> str:
        return f"plain:{password}"

    def verify(self, password: str, password_hash: str) -> bool:
        return password_hash == f"plain:{password}"


class FakeTokenManager:
    """Deterministic token manager that keeps token and digest distinguishable."""

    def __init__(self) -> None:
        self._issued = 0

    def generate(self) -> str:
        self._issued += 1
        return f"token-{self._issued}"

    def digest(self, token: str) -> str:
        return f"sha256:{token}"


@dataclass
class InMemoryUserRepository:
    users: dict[int, User] = field(default_factory=dict)
    username_queries: list[str] = field(default_factory=list)
    id_queries: list[int] = field(default_factory=list)

    @classmethod
    def from_users(cls, *users: User) -> InMemoryUserRepository:
        return cls(users={user.id: user for user in users})

    def get_by_username(self, username: str) -> User | None:
        self.username_queries.append(username)
        return next((u for u in self.users.values() if u.username == username), None)

    def get_by_id(self, user_id: int) -> User | None:
        self.id_queries.append(user_id)
        return self.users.get(user_id)


@dataclass
class InMemorySessionRepository:
    sessions: dict[str, Session] = field(default_factory=dict)
    save_calls: int = 0
    revoke_calls: list[tuple[str, datetime]] = field(default_factory=list)

    def save(self, session: Session) -> None:
        self.save_calls += 1
        self.sessions[session.token_hash] = session

    def get_by_token_hash(self, token_hash: str) -> Session | None:
        return self.sessions.get(token_hash)

    def revoke(self, token_hash: str, revoked_at: datetime) -> None:
        self.revoke_calls.append((token_hash, revoked_at))
        session = self.sessions.get(token_hash)
        if session is not None:
            session.revoke(revoked_at)


DEFAULT_OVERVIEWS: dict[str, BranchOverview] = {
    TEHRAN: BranchOverview(
        branch=TEHRAN,
        customers_count=75,
        posted_invoices_count=1388,
        active_services_count=7,
        net_sales_rial=581_875_924_000,
    ),
    ISFAHAN: BranchOverview(
        branch=ISFAHAN,
        customers_count=75,
        posted_invoices_count=1432,
        active_services_count=7,
        net_sales_rial=579_174_889_000,
    ),
}


class TestHashEmbedder(HashTextEmbedder):
    """Deterministic 1536-dimensional embedder for integration tests.

    It intentionally avoids model downloads and external APIs. Word-token
    feature hashing keeps the semantic expectations of the knowledge fixtures
    while exercising the real pgvector storage and cosine search.
    """

    def __init__(self, dimensions: int = 1536) -> None:
        super().__init__(dimensions=dimensions)


@dataclass
class FakeBranchOverviewRepository:
    overviews: dict[str, BranchOverview] = field(
        default_factory=lambda: dict(DEFAULT_OVERVIEWS)
    )
    requested_branches: list[str] = field(default_factory=list)

    def get_overview(self, branch: str) -> BranchOverview:
        self.requested_branches.append(branch)
        return self.overviews.get(
            branch,
            BranchOverview(
                branch=branch,
                customers_count=0,
                posted_invoices_count=0,
                active_services_count=0,
                net_sales_rial=0,
            ),
        )
