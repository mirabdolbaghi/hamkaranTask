from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache

DEFAULT_DATABASE_URL = "postgresql://erp:local_demo@127.0.0.1:55432/erp"
DEFAULT_SESSION_COOKIE_NAME = "erp_session"
DEFAULT_SESSION_TTL_HOURS = 12


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True, slots=True)
class Settings:
    database_url: str
    session_cookie_name: str
    session_ttl_hours: int
    cookie_secure: bool


@lru_cache
def get_settings() -> Settings:
    return Settings(
        database_url=os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL),
        session_cookie_name=os.getenv("SESSION_COOKIE_NAME", DEFAULT_SESSION_COOKIE_NAME),
        session_ttl_hours=int(os.getenv("SESSION_TTL_HOURS", str(DEFAULT_SESSION_TTL_HOURS))),
        cookie_secure=_env_bool("COOKIE_SECURE"),
    )
