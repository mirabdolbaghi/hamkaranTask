"""DTOs and ports for the tool-calling ERP assistant agent."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from erp.application.knowledge.dto import KnowledgeSearchHit


@dataclass(frozen=True, slots=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ToolDefinition:
    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True, slots=True)
class ChatMessage:
    role: str
    content: str | None = None
    tool_calls: tuple[ToolCall, ...] = ()
    tool_call_id: str | None = None
    name: str | None = None


@dataclass(frozen=True, slots=True)
class AssistantTurn:
    content: str = ""
    tool_calls: tuple[ToolCall, ...] = ()


class ChatModel(Protocol):
    """An OpenAI-compatible chat-completions model with tool calling."""

    def complete(
        self,
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolDefinition],
    ) -> AssistantTurn: ...


@dataclass(frozen=True, slots=True)
class ToolOutcome:
    """Common invocation metadata for executed and traced tool calls."""

    name: str
    arguments: dict[str, Any]
    ok: bool


@dataclass(frozen=True, slots=True)
class ToolExecution(ToolOutcome):
    content: str
    data: Any = None
    sources: tuple[KnowledgeSearchHit, ...] = ()


@dataclass(frozen=True, slots=True)
class ToolCallTrace(ToolOutcome):
    result: Any


@dataclass(frozen=True, slots=True)
class AgentAnswer:
    message: str
    reply: str
    sources: tuple[KnowledgeSearchHit, ...]
    tool_calls: tuple[ToolCallTrace, ...]


@dataclass(frozen=True, slots=True)
class AgentHistoryMessage:
    role: str
    content: str
