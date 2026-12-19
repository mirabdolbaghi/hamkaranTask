from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from erp.infrastructure.db.migrate import checksum, discover_migrations


def test_discover_migrations_returns_sorted_paths(tmp_path: Path) -> None:
    for name in ("0002_second.sql", "0001_first.sql", "0010_tenth.sql"):
        (tmp_path / name).write_text("SELECT 1;", encoding="utf-8")

    files = discover_migrations(tmp_path)

    assert [path.name for path in files] == [
        "0001_first.sql",
        "0002_second.sql",
        "0010_tenth.sql",
    ]


def test_discover_migrations_ignores_non_sql_files(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("notes", encoding="utf-8")
    (tmp_path / "0001_first.sql").write_text("SELECT 1;", encoding="utf-8")

    files = discover_migrations(tmp_path)

    assert [path.name for path in files] == ["0001_first.sql"]


@pytest.mark.parametrize(
    "name",
    ["1_bad.sql", "0001_Bad.sql", "0001-bad.sql", "0001_.sql", "00001_bad.sql"],
)
def test_discover_migrations_rejects_invalid_names(tmp_path: Path, name: str) -> None:
    (tmp_path / name).write_text("SELECT 1;", encoding="utf-8")

    with pytest.raises(RuntimeError, match="invalid migration filename"):
        discover_migrations(tmp_path)


def test_discover_migrations_rejects_missing_directory(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="migrations directory not found"):
        discover_migrations(tmp_path / "missing")


def test_checksum_is_sha256_of_file_bytes(tmp_path: Path) -> None:
    path = tmp_path / "0001_first.sql"
    path.write_text("SELECT 1;\n", encoding="utf-8")

    assert checksum(path) == hashlib.sha256(path.read_bytes()).hexdigest()
