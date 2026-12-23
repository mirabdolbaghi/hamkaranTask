"""Use cases for managing the assistant's manager-controlled instructions."""

from __future__ import annotations

from erp.application.identity.authorization import ensure_permission
from erp.domain.identity.models import Permission, User

from .ports import AgentPromptRepository

MAX_AGENT_PROMPT_LENGTH = 4000


def _clean_prompt(prompt: str) -> str:
    cleaned = prompt.strip()
    if len(cleaned) > MAX_AGENT_PROMPT_LENGTH:
        raise ValueError(
            f"prompt must be at most {MAX_AGENT_PROMPT_LENGTH} characters"
        )
    return cleaned


class GetAgentPrompt:
    """Read the manager-controlled agent instructions."""

    def __init__(self, repository: AgentPromptRepository) -> None:
        self._repository = repository

    def execute(self, user: User) -> str:
        ensure_permission(user, Permission.MANAGE_AGENT_PROMPT)
        return self._repository.get_prompt()


class UpdateAgentPrompt:
    """Replace the manager-controlled agent instructions."""

    def __init__(self, repository: AgentPromptRepository) -> None:
        self._repository = repository

    def execute(self, user: User, prompt: str) -> str:
        ensure_permission(user, Permission.MANAGE_AGENT_PROMPT)
        cleaned = _clean_prompt(prompt)
        return self._repository.set_prompt(cleaned, updated_by=user.id)
