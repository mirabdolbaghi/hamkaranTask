from __future__ import annotations

import pytest

from erp.infrastructure.config import (
    DEFAULT_DATABASE_URL,
    DEFAULT_SESSION_COOKIE_NAME,
    DEFAULT_SESSION_TTL_HOURS,
    Settings,
    get_settings,
)

ENV_VARS = ("DATABASE_URL", "SESSION_COOKIE_NAME", "SESSION_TTL_HOURS", "COOKIE_SECURE")


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch):
    for name in ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def test_defaults() -> None:
    settings = get_settings()

    assert settings == Settings(
        database_url=DEFAULT_DATABASE_URL,
        session_cookie_name=DEFAULT_SESSION_COOKIE_NAME,
        session_ttl_hours=DEFAULT_SESSION_TTL_HOURS,
        cookie_secure=False,
    )
    assert settings.session_cookie_name == "erp_session"
    assert settings.session_ttl_hours == 12
    assert settings.cookie_secure is False


def test_environment_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@host:5432/db")
    monkeypatch.setenv("SESSION_COOKIE_NAME", "custom_session")
    monkeypatch.setenv("SESSION_TTL_HOURS", "6")
    monkeypatch.setenv("COOKIE_SECURE", "true")

    settings = get_settings()

    assert settings == Settings(
        database_url="postgresql://u:p@host:5432/db",
        session_cookie_name="custom_session",
        session_ttl_hours=6,
        cookie_secure=True,
    )


@pytest.mark.parametrize("raw", ["1", "true", "TRUE", "yes", "on", " On "])
def test_cookie_secure_truthy_values(monkeypatch: pytest.MonkeyPatch, raw: str) -> None:
    monkeypatch.setenv("COOKIE_SECURE", raw)
    assert get_settings().cookie_secure is True


@pytest.mark.parametrize("raw", ["0", "false", "no", "off", "", "random"])
def test_cookie_secure_falsy_values(monkeypatch: pytest.MonkeyPatch, raw: str) -> None:
    monkeypatch.setenv("COOKIE_SECURE", raw)
    assert get_settings().cookie_secure is False
