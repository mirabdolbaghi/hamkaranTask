from __future__ import annotations

import pytest

from erp.infrastructure.config import (
    DEFAULT_DATABASE_URL,
    DEFAULT_EMBEDDING_API_BASE,
    DEFAULT_EMBEDDING_BATCH_SIZE,
    DEFAULT_EMBEDDING_DEVICE,
    DEFAULT_EMBEDDING_DIMENSIONS,
    DEFAULT_EMBEDDING_MODEL,
    DEFAULT_EMBEDDING_PROVIDER,
    DEFAULT_EMBEDDING_TIMEOUT_SECONDS,
    DEFAULT_SESSION_COOKIE_NAME,
    DEFAULT_SESSION_TTL_HOURS,
    Settings,
    get_settings,
)

ENV_VARS = (
    "DATABASE_URL",
    "SESSION_COOKIE_NAME",
    "SESSION_TTL_HOURS",
    "COOKIE_SECURE",
    "EMBEDDING_PROVIDER",
    "EMBEDDING_MODEL",
    "EMBEDDING_DIMENSIONS",
    "EMBEDDING_API_BASE",
    "EMBEDDING_API_KEY",
    "EMBEDDING_DEVICE",
    "EMBEDDING_BATCH_SIZE",
    "EMBEDDING_TIMEOUT_SECONDS",
)


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    for name in ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ENV_FILE", str(tmp_path / "missing.env"))


def test_defaults() -> None:
    settings = get_settings()

    assert settings == Settings(
        database_url=DEFAULT_DATABASE_URL,
        session_cookie_name=DEFAULT_SESSION_COOKIE_NAME,
        session_ttl_hours=DEFAULT_SESSION_TTL_HOURS,
        cookie_secure=False,
        embedding_provider=DEFAULT_EMBEDDING_PROVIDER,
        embedding_model=DEFAULT_EMBEDDING_MODEL,
        embedding_dimensions=DEFAULT_EMBEDDING_DIMENSIONS,
        embedding_api_base=DEFAULT_EMBEDDING_API_BASE,
        embedding_api_key="",
        embedding_device=DEFAULT_EMBEDDING_DEVICE,
        embedding_batch_size=DEFAULT_EMBEDDING_BATCH_SIZE,
        embedding_timeout_seconds=DEFAULT_EMBEDDING_TIMEOUT_SECONDS,
    )
    assert settings.session_cookie_name == "erp_session"
    assert settings.session_ttl_hours == 12
    assert settings.cookie_secure is False
    assert settings.embedding_provider == "huggingface"
    assert settings.embedding_model == "intfloat/multilingual-e5-base"
    assert settings.embedding_dimensions == 768


def test_environment_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@host:5432/db")
    monkeypatch.setenv("SESSION_COOKIE_NAME", "custom_session")
    monkeypatch.setenv("SESSION_TTL_HOURS", "6")
    monkeypatch.setenv("COOKIE_SECURE", "true")
    monkeypatch.setenv("EMBEDDING_PROVIDER", "openai")
    monkeypatch.setenv("EMBEDDING_MODEL", "text-embedding-3-small")
    monkeypatch.setenv("EMBEDDING_DIMENSIONS", "768")
    monkeypatch.setenv("EMBEDDING_API_BASE", "https://api.example.com/v1")
    monkeypatch.setenv("EMBEDDING_API_KEY", "test-key")
    monkeypatch.setenv("EMBEDDING_DEVICE", "cuda")
    monkeypatch.setenv("EMBEDDING_BATCH_SIZE", "16")
    monkeypatch.setenv("EMBEDDING_TIMEOUT_SECONDS", "12.5")

    settings = get_settings()

    assert settings == Settings(
        database_url="postgresql://u:p@host:5432/db",
        session_cookie_name="custom_session",
        session_ttl_hours=6,
        cookie_secure=True,
        embedding_provider="openai",
        embedding_model="text-embedding-3-small",
        embedding_dimensions=768,
        embedding_api_base="https://api.example.com/v1",
        embedding_api_key="test-key",
        embedding_device="cuda",
        embedding_batch_size=16,
        embedding_timeout_seconds=12.5,
    )


@pytest.mark.parametrize("raw", ["1", "true", "TRUE", "yes", "on", " On "])
def test_cookie_secure_truthy_values(monkeypatch: pytest.MonkeyPatch, raw: str) -> None:
    monkeypatch.setenv("COOKIE_SECURE", raw)
    assert get_settings().cookie_secure is True


@pytest.mark.parametrize("raw", ["0", "false", "no", "off", "", "random"])
def test_cookie_secure_falsy_values(monkeypatch: pytest.MonkeyPatch, raw: str) -> None:
    monkeypatch.setenv("COOKIE_SECURE", raw)
    assert get_settings().cookie_secure is False


def test_env_file_values(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\ufeff# comment\n"
        'DATABASE_URL="postgresql://file@db:5432/erp"\n'
        "SESSION_COOKIE_NAME='file_session'\n"
        "SESSION_TTL_HOURS=6\n"
        "COOKIE_SECURE=yes\n"
        "export EMBEDDING_PROVIDER=openai\n"
        "EMBEDDING_MODEL=text-embedding-3-small\n"
        "EMBEDDING_DIMENSIONS=768\n"
        "EMBEDDING_API_BASE=https://api.example.com/v1\n"
        "EMBEDDING_API_KEY=file-key\n"
        "EMBEDDING_DEVICE=cuda\n"
        "EMBEDDING_BATCH_SIZE=16\n"
        "EMBEDDING_TIMEOUT_SECONDS=12.5\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("ENV_FILE", str(env_file))

    settings = get_settings()

    assert settings == Settings(
        database_url="postgresql://file@db:5432/erp",
        session_cookie_name="file_session",
        session_ttl_hours=6,
        cookie_secure=True,
        embedding_provider="openai",
        embedding_model="text-embedding-3-small",
        embedding_dimensions=768,
        embedding_api_base="https://api.example.com/v1",
        embedding_api_key="file-key",
        embedding_device="cuda",
        embedding_batch_size=16,
        embedding_timeout_seconds=12.5,
    )


def test_environment_overrides_env_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "DATABASE_URL=postgresql://file@db:5432/erp\n"
        "EMBEDDING_PROVIDER=openai\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("ENV_FILE", str(env_file))
    monkeypatch.setenv("DATABASE_URL", "postgresql://process@host:5432/erp")

    settings = get_settings()

    assert settings.database_url == "postgresql://process@host:5432/erp"
    assert settings.embedding_provider == "openai"


def test_invalid_env_file_line(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("NOT_A_ASSIGNMENT\n", encoding="utf-8")
    monkeypatch.setenv("ENV_FILE", str(env_file))

    with pytest.raises(RuntimeError, match="invalid line 1"):
        get_settings()
