"""PostgreSQL adapter for persistent agent prompt settings."""

from __future__ import annotations

import psycopg
from psycopg.rows import dict_row


class PostgresAgentPromptRepository:
    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    def get_prompt(self) -> str:
        with self._conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT prompt FROM agent.prompt_settings WHERE id = 1"
            )
            row = cur.fetchone()
        return str(row["prompt"]) if row is not None else ""

    def set_prompt(self, prompt: str, *, updated_by: int) -> str:
        with self._conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                INSERT INTO agent.prompt_settings (id, prompt, updated_by)
                VALUES (1, %s, %s)
                ON CONFLICT (id) DO UPDATE
                SET prompt = EXCLUDED.prompt,
                    updated_by = EXCLUDED.updated_by,
                    updated_at = now()
                RETURNING prompt
                """,
                (prompt, updated_by),
            )
            row = cur.fetchone()
        assert row is not None
        return str(row["prompt"])
