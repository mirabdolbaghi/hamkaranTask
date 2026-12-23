"""Persistent agent configuration ports."""

from __future__ import annotations

from typing import Protocol


class AgentPromptRepository(Protocol):
    """Store the manager-provided instructions injected into agent prompts."""

    def get_prompt(self) -> str: ...

    def set_prompt(self, prompt: str, *, updated_by: int) -> str: ...
