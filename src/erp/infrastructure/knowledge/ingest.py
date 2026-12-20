"""Ingest markdown files from the knowledge directory into pgvector.

Usage:
    python -m erp.infrastructure.knowledge.ingest
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from erp.application.knowledge.dto import IngestResult, TextEmbedder
from erp.application.knowledge.service import IngestKnowledge
from erp.infrastructure.config import Settings, get_settings
from erp.infrastructure.db.knowledge import PostgresKnowledgeRepository
from erp.infrastructure.knowledge.embedding import create_text_embedder
from erp.infrastructure.knowledge.loader import load_knowledge_directory

logger = logging.getLogger("erp.knowledge.ingest")
DEFAULT_KNOWLED_DIR = "knowledge"

def ingest_knowledge(
    conn: psycopg.Connection,
    directory: Path = DEFAULT_KNOWLED_DIR,
    embedder: TextEmbedder | None = None,
    settings: Settings | None = None,
) -> IngestResult:
    documents = load_knowledge_directory(directory)
    use_case = IngestKnowledge(
        PostgresKnowledgeRepository(conn),
        embedder or create_text_embedder(settings or get_settings()),
    )
    return use_case.execute(documents)


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    settings = get_settings()
    directory = Path(DEFAULT_KNOWLED_DIR)
    with psycopg.connect(
        settings.database_url,
        autocommit=True,
        row_factory=dict_row,
    ) as conn:
        result = ingest_knowledge(conn, directory)
    logger.info(
        "ingested %d knowledge document(s) from %s",
        result.documents_count,
        directory.resolve(),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
