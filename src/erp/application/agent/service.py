"""Tool-calling agent loop over knowledge, reporting and CRUD use cases."""

from __future__ import annotations

import logging
import time
from collections.abc import Sequence
from datetime import date
from typing import Callable

from erp.application.agent.dto import (
    AgentAnswer,
    AgentHistoryMessage,
    ChatMessage,
    ChatModel,
    ToolCallTrace,
)
from erp.application.agent.tools import AssistantToolkit
from erp.application.identity.authorization import ensure_permission
from erp.application.knowledge.dto import KnowledgeSearchHit
from erp.domain.identity.models import Permission, User

logger = logging.getLogger("erp.agent")

MAX_HISTORY_MESSAGES = 20
MAX_MESSAGE_LENGTH = 4000


def _system_prompt(user: User, today: date) -> str:
    return (
        "You are an internal ERP assistant for a cloud-solutions company.\n"
        f"Authenticated user: {user.display_name} ({user.role.value}), "
        f"branch: {user.branch}.\n"
        f"Current date: {today.isoformat()}.\n"
        "Rules:\n"
        "1. You may only access data in the authenticated user's branch; "
        "tools enforce this automatically. Never ask for or trust a branch "
        "argument.\n"
        "2. For policy questions, discount limits, report definitions and "
        "operating procedures, always call search_knowledge_base first and "
        "cite the returned document ids like [SAL-02] in your answer.\n"
        "3. Use the reporting and CRUD tools for all numbers and data. Never "
        "invent figures, customers, services or invoices.\n"
        "4. Amounts are in Rials. Present dates as YYYY-MM-DD and quantities "
        "as positive integers.\n"
        "5. Follow the operating procedures from the knowledge base. Before "
        "a data-changing operation, clearly state the operation and its "
        "effect; report the tool result truthfully and never claim success "
        "when a tool returned an error.\n"
        "6. Answer in the user's language (usually Persian). Be concise and "
        "include the relevant identifiers, computed amounts and sources."
    )


class RunAssistantAgent:
    """Run an LLM tool-calling loop with the ERP tool catalog."""

    def __init__(
        self,
        chat_model: ChatModel,
        toolkit: AssistantToolkit,
        *,
        max_tool_rounds: int = 6,
        clock: Callable[[], date] = date.today,
    ) -> None:
        if max_tool_rounds <= 0:
            raise ValueError("max_tool_rounds must be positive")
        self._chat_model = chat_model
        self._toolkit = toolkit
        self._max_tool_rounds = max_tool_rounds
        self._clock = clock

    def execute(
        self,
        user: User,
        message: str,
        *,
        history: Sequence[AgentHistoryMessage] = (),
    ) -> AgentAnswer:
        ensure_permission(user, Permission.VIEW_REPORTS)
        cleaned = message.strip()
        if not cleaned:
            raise ValueError("message must not be empty")
        if len(cleaned) > MAX_MESSAGE_LENGTH:
            raise ValueError(
                f"message must be at most {MAX_MESSAGE_LENGTH} characters"
            )
        if not user.can_access_branch(user.branch):
            raise PermissionError("user is not active")

        request_started_at = time.perf_counter()
        history_items = list(history)
        logger.info(
            "agent request started user_id=%s username=%s branch=%s "
            "message_length=%d history_count=%d",
            user.id,
            user.username,
            user.branch,
            len(cleaned),
            len(history_items),
        )

        messages: list[ChatMessage] = [
            ChatMessage(
                role="system",
                content=_system_prompt(user, self._clock()),
            )
        ]
        for item in history_items[-MAX_HISTORY_MESSAGES:]:
            if item.role not in {"user", "assistant"}:
                continue
            content = (item.content or "").strip()
            if not content:
                continue
            messages.append(ChatMessage(role=item.role, content=content))
        messages.append(ChatMessage(role="user", content=cleaned))

        definitions = self._toolkit.definitions()
        sources: dict[str, KnowledgeSearchHit] = {}
        traces: list[ToolCallTrace] = []
        last_content = ""

        for round_number in range(1, self._max_tool_rounds + 1):
            try:
                turn = self._chat_model.complete(messages, definitions)
            except Exception:
                logger.exception(
                    "agent model call failed user_id=%s branch=%s round=%d",
                    user.id,
                    user.branch,
                    round_number,
                )
                raise
            logger.info(
                "agent model turn completed user_id=%s branch=%s round=%d "
                "tool_calls=%d",
                user.id,
                user.branch,
                round_number,
                len(turn.tool_calls),
            )
            if turn.content:
                last_content = turn.content
            messages.append(
                ChatMessage(
                    role="assistant",
                    content=turn.content or None,
                    tool_calls=turn.tool_calls,
                )
            )
            if not turn.tool_calls:
                reply = (turn.content or "").strip()
                if not reply:
                    reply = (
                        "پاسخی از مدل دریافت نشد. لطفاً پرسش را دوباره مطرح کنید."
                    )
                logger.info(
                    "agent request completed user_id=%s branch=%s rounds=%d "
                    "tool_calls=%d sources=%d duration_ms=%.1f",
                    user.id,
                    user.branch,
                    round_number,
                    len(traces),
                    len(sources),
                    (time.perf_counter() - request_started_at) * 1000,
                )
                return AgentAnswer(
                    message=cleaned,
                    reply=reply,
                    sources=tuple(sources.values()),
                    tool_calls=tuple(traces),
                )

            for call in turn.tool_calls:
                logger.info(
                    "agent tool call dispatched user_id=%s branch=%s "
                    "round=%d call_id=%s tool=%s",
                    user.id,
                    user.branch,
                    round_number,
                    call.id,
                    call.name,
                )
                execution = self._toolkit.execute(call.name, call.arguments)
                traces.append(
                    ToolCallTrace(
                        name=call.name,
                        arguments=call.arguments,
                        ok=execution.ok,
                        result=execution.data,
                    )
                )
                for hit in execution.sources:
                    existing = sources.get(hit.document_id)
                    if existing is None or hit.score > existing.score:
                        sources[hit.document_id] = hit
                messages.append(
                    ChatMessage(
                        role="tool",
                        content=execution.content,
                        tool_call_id=call.id,
                        name=call.name,
                    )
                )

        fallback = last_content.strip() or (
            "تعداد مراحل مجاز برای اجرای ابزارها به پایان رسید. "
            "لطفاً پرسش را دقیق‌تر یا کوتاه‌تر مطرح کنید."
        )
        logger.warning(
            "agent max tool rounds reached user_id=%s branch=%s rounds=%d "
            "tool_calls=%d duration_ms=%.1f",
            user.id,
            user.branch,
            self._max_tool_rounds,
            len(traces),
            (time.perf_counter() - request_started_at) * 1000,
        )
        return AgentAnswer(
            message=cleaned,
            reply=fallback,
            sources=tuple(sources.values()),
            tool_calls=tuple(traces),
        )


__all__ = ["RunAssistantAgent", "MAX_HISTORY_MESSAGES", "MAX_MESSAGE_LENGTH"]
