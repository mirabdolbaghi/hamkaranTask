from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from erp.infrastructure.knowledge.loader import (
    load_knowledge_directory,
    parse_markdown_document,
)


def _write(path: Path, content: str) -> Path:
    path.write_text(content, encoding="utf-8")
    return path


def test_parse_markdown_document_extracts_header_validity_and_body(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "SAL-02.md",
        "# SAL-02 | تخفیف خدمات | معتبر از ۲۰۲۶/۰۱/۰۱\n"
        "سقف تخفیف برای مشتری طلایی ۱۰ درصد است.\n",
    )

    document = parse_markdown_document(path)

    assert document.document_id == "SAL-02"
    assert document.title == "تخفیف خدمات"
    assert document.valid_from == date(2026, 1, 1)
    assert document.body == "سقف تخفیف برای مشتری طلایی ۱۰ درصد است."


def test_parse_markdown_document_reads_valid_from_from_validity_range(
    tmp_path: Path,
) -> None:
    path = _write(
        tmp_path / "SAL-01.md",
        "# SAL-01 | بایگانی | اعتبار از ۲۰۲۵/۰۱/۰۱ تا ۲۰۲۵/۱۲/۳۱\n"
        "این بخشنامه از اعتبار خارج شد.\n",
    )

    document = parse_markdown_document(path)

    assert document.valid_from == date(2025, 1, 1)


def test_parse_markdown_document_requires_body(tmp_path: Path) -> None:
    invalid_header = _write(tmp_path / "bad.md", "بدون سرصفحه\nمتن")
    no_body = _write(tmp_path / "empty.md", "# DOC-1 | عنوان | معتبر از ۲۰۲۶/۰۱/۰۱\n")

    with pytest.raises(ValueError, match="invalid knowledge header"):
        parse_markdown_document(invalid_header)
    with pytest.raises(ValueError, match="no body"):
        parse_markdown_document(no_body)


def test_load_knowledge_directory_sorts_and_rejects_duplicates(tmp_path: Path) -> None:
    _write(
        tmp_path / "z.md",
        "# DOC-2 | دوم | معتبر از ۲۰۲۶/۰۱/۰۱\nمتن دوم",
    )
    _write(
        tmp_path / "a.md",
        "# DOC-1 | اول | معتبر از ۲۰۲۶/۰۱/۰۱\nمتن اول",
    )

    documents = load_knowledge_directory(tmp_path)

    assert [document.document_id for document in documents] == ["DOC-1", "DOC-2"]

    _write(
        tmp_path / "dup.md",
        "# DOC-1 | تکراری | معتبر از ۲۰۲۶/۰۱/۰۱\nمتن تکراری",
    )
    with pytest.raises(ValueError, match="duplicate knowledge document id"):
        load_knowledge_directory(tmp_path)
    with pytest.raises(RuntimeError, match="knowledge directory not found"):
        load_knowledge_directory(tmp_path / "missing")


def test_real_knowledge_directory_contains_expected_documents() -> None:
    directory = Path(__file__).resolve().parents[3] / "knowledge"

    documents = load_knowledge_directory(directory)

    assert {document.document_id for document in documents} == {
        "CRM-01",
        "FIN-01",
        "FIN-02",
        "OPS-01",
        "OPS-02",
        "SAL-01",
        "SAL-02",
    }
    assert all(document.body for document in documents)
