"""Load markdown knowledge documents from the knowledge directory."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from erp.application.knowledge.dto import ParsedKnowledgeDocument

_HEADER = re.compile(
    r"^#\s*(?P<document_id>[A-Za-z0-9][A-Za-z0-9_-]*)\s*\|\s*"
    r"(?P<title>[^|]+?)\s*\|\s*(?P<validity>.+?)\s*$"
)
_DATE = re.compile(r"(\d{4})/(\d{1,2})/(\d{1,2})")
_DIGITS = str.maketrans(
    "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩",
    "01234567890123456789",
)


def _ascii_digits(value: str) -> str:
    return value.translate(_DIGITS)


def _parse_date(value: str) -> date:
    match = _DATE.search(_ascii_digits(value))
    if match is None:
        raise ValueError(f"invalid validity date: {value!r}")
    year, month, day = (int(part) for part in match.groups())
    return date(year, month, day)


def _parse_valid_from(value: str) -> date | None:
    match = _DATE.search(_ascii_digits(value))
    if match is None:
        return None
    return _parse_date(match.group(0))


def parse_markdown_document(path: Path) -> ParsedKnowledgeDocument:
    text = path.read_text(encoding="utf-8-sig")
    lines = text.splitlines()
    header_index: int | None = None
    match: re.Match[str] | None = None
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        match = _HEADER.match(line.strip())
        if match is None:
            raise ValueError(f"{path.name}: invalid knowledge header: {line!r}")
        header_index = index
        break

    if header_index is None or match is None:
        raise ValueError(f"{path.name}: empty knowledge document")

    body = "\n".join(lines[header_index + 1 :]).strip()
    if not body:
        raise ValueError(f"{path.name}: knowledge document has no body")

    return ParsedKnowledgeDocument(
        document_id=match.group("document_id").strip().upper(),
        title=match.group("title").strip(),
        valid_from=_parse_valid_from(match.group("validity")),
        body=body,
    )


def load_knowledge_directory(directory: Path) -> list[ParsedKnowledgeDocument]:
    if not directory.is_dir():
        raise RuntimeError(f"knowledge directory not found: {directory.resolve()}")

    documents: list[ParsedKnowledgeDocument] = []
    seen_ids: set[str] = set()
    for path in sorted(directory.glob("*.md")):
        document = parse_markdown_document(path)
        if document.document_id in seen_ids:
            raise ValueError(f"duplicate knowledge document id: {document.document_id}")
        seen_ids.add(document.document_id)
        documents.append(document)

    if not documents:
        raise RuntimeError(f"no markdown knowledge documents found in {directory.resolve()}")
    return documents
