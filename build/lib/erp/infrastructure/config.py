from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DEFAULT_DATABASE_URL = "postgresql://erp:local_demo@127.0.0.1:55432/erp"
DEFAULT_SESSION_COOKIE_NAME = "erp_session"
DEFAULT_SESSION_TTL_HOURS = 12
DEFAULT_ENV_FILE = ".env"
DEFAULT_EMBEDDING_PROVIDER = "huggingface"
DEFAULT_EMBEDDING_MODEL = "intfloat/multilingual-e5-base"
DEFAULT_EMBEDDING_DIMENSIONS = 768
DEFAULT_EMBEDDING_API_BASE = "https://api.openai.com/v1"
DEFAULT_EMBEDDING_DEVICE = "cpu"
DEFAULT_EMBEDDING_BATCH_SIZE = 32
DEFAULT_EMBEDDING_TIMEOUT_SECONDS = 30.0


def _load_env_file(path_value: str) -> dict[str, str]:
    """Read a simple KEY=VALUE .env file without requiring third-party packages.

    Missing files are treated as empty so defaults and process environment
    variables continue to work in containers and tests.
    """
    path = Path(path_value)
    if not path.is_file():
        return {}

    values: dict[str, str] = {}
    for line_number, raw_line in enumerate(
        path.read_text(encoding="utf-8-sig").splitlines(), start=1
    ):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            raise RuntimeError(
                f"invalid line {line_number} in {path}: expected KEY=VALUE"
            )
        key, value = line.split("=", 1)
        key = key.strip()
        if not key:
            raise RuntimeError(f"invalid line {line_number} in {path}: empty key")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        values[key] = value
    return values


def _bool_value(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True, slots=True)
class Settings:
    database_url: str
    session_cookie_name: str
    session_ttl_hours: int
    cookie_secure: bool
    embedding_provider: str = DEFAULT_EMBEDDING_PROVIDER
    embedding_model: str = DEFAULT_EMBEDDING_MODEL
    embedding_dimensions: int = DEFAULT_EMBEDDING_DIMENSIONS
    embedding_api_base: str = DEFAULT_EMBEDDING_API_BASE
    embedding_api_key: str = ""
    embedding_device: str = DEFAULT_EMBEDDING_DEVICE
    embedding_batch_size: int = DEFAULT_EMBEDDING_BATCH_SIZE
    embedding_timeout_seconds: float = DEFAULT_EMBEDDING_TIMEOUT_SECONDS


@lru_cache
def get_settings() -> Settings:
    env_file = _load_env_file(os.getenv("ENV_FILE", DEFAULT_ENV_FILE))

    def read(name: str, default: str) -> str:
        if name in os.environ:
            return os.environ[name]
        return env_file.get(name, default)

    return Settings(
        database_url=read("DATABASE_URL", DEFAULT_DATABASE_URL),
        session_cookie_name=read("SESSION_COOKIE_NAME", DEFAULT_SESSION_COOKIE_NAME),
        session_ttl_hours=int(read("SESSION_TTL_HOURS", str(DEFAULT_SESSION_TTL_HOURS))),
        cookie_secure=_bool_value(read("COOKIE_SECURE", "false")),
        embedding_provider=read("EMBEDDING_PROVIDER", DEFAULT_EMBEDDING_PROVIDER),
        embedding_model=read("EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL),
        embedding_dimensions=int(
            read("EMBEDDING_DIMENSIONS", str(DEFAULT_EMBEDDING_DIMENSIONS))
        ),
        embedding_api_base=read("EMBEDDING_API_BASE", DEFAULT_EMBEDDING_API_BASE),
        embedding_api_key=read("EMBEDDING_API_KEY", ""),
        embedding_device=read("EMBEDDING_DEVICE", DEFAULT_EMBEDDING_DEVICE),
        embedding_batch_size=int(
            read("EMBEDDING_BATCH_SIZE", str(DEFAULT_EMBEDDING_BATCH_SIZE))
        ),
        embedding_timeout_seconds=float(
            read("EMBEDDING_TIMEOUT_SECONDS", str(DEFAULT_EMBEDDING_TIMEOUT_SECONDS))
        ),
    )
