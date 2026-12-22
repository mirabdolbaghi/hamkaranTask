"""OpenAI-compatible chat-completions LLM adapter."""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

import requests

from erp.application.agent.dto import (
    AssistantTurn,
    ChatMessage,
    ToolCall,
    ToolDefinition,
)
from erp.infrastructure.config import Settings


class OpenAICompatibleChatModel:
    """Tool-calling chat client for OpenAI-compatible APIs."""

    def __init__(
        self,
        model: str,
        *,
        api_base: str,
        api_key: str = "",
        timeout_seconds: float = 60.0,
        temperature: float = 0.0,
        client: requests.Session | None = None,
    ) -> None:
        self._model = model.strip()
        self._api_base = api_base.rstrip("/")
        self._api_key = api_key.strip()
        self._temperature = temperature
        self._timeout = timeout_seconds
        self._client = client or requests.Session()
        self._owns_client = client is None

    @property
    def model_name(self) -> str:
        return self._model

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> OpenAICompatibleChatModel:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def complete(
        self,
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolDefinition],
    ) -> AssistantTurn:
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": [_serialize_message(message) for message in messages],
            "temperature": self._temperature,
        }
        if tools:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": tool.parameters,
                    },
                }
                for tool in tools
            ]
            payload["tool_choice"] = "auto"

        response = self._post(payload)
        try:
            response.raise_for_status()
        except requests.HTTPError as exc:
            detail = exc.response.text[:500]
            raise RuntimeError(
                f"LLM API request failed with {exc.response.status_code}: {detail}"
            ) from exc

        body = response.json()
        choices = body.get("choices")
        if not isinstance(choices, list) or not choices:
            raise RuntimeError("LLM API response does not contain any choices")
        message = choices[0].get("message")
        if not isinstance(message, dict):
            raise RuntimeError("LLM API response contains an invalid message")

        content = message.get("content")
        if content is None:
            content_text = ""
        elif isinstance(content, str):
            content_text = content
        else:
            content_text = str(content)

        raw_calls = message.get("tool_calls") or []
        if not isinstance(raw_calls, list):
            raise RuntimeError("LLM API response contains invalid tool_calls")
        tool_calls: list[ToolCall] = []
        for index, raw_call in enumerate(raw_calls):
            if not isinstance(raw_call, dict):
                raise RuntimeError("LLM API response contains an invalid tool call")
            function = raw_call.get("function")
            if not isinstance(function, dict) or not function.get("name"):
                raise RuntimeError("LLM API tool call has no function name")
            raw_arguments = function.get("arguments", "{}")
            if isinstance(raw_arguments, dict):
                arguments = raw_arguments
            elif isinstance(raw_arguments, str):
                if not raw_arguments.strip():
                    arguments = {}
                else:
                    try:
                        parsed = json.loads(raw_arguments)
                    except json.JSONDecodeError as exc:
                        raise RuntimeError(
                            f"LLM API returned invalid JSON arguments for "
                            f"{function['name']}: {exc}"
                        ) from exc
                    if not isinstance(parsed, dict):
                        raise RuntimeError(
                            "LLM API tool call arguments must be a JSON object"
                        )
                    arguments = parsed
            else:
                raise RuntimeError("LLM API tool call arguments are invalid")
            tool_calls.append(
                ToolCall(
                    id=str(raw_call.get("id") or f"call_{index}"),
                    name=str(function["name"]),
                    arguments=arguments,
                )
            )
        return AssistantTurn(content=content_text, tool_calls=tuple(tool_calls))

    def _post(self, payload: dict[str, Any]) -> requests.Response:
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return self._client.post(
            f"{self._api_base}/chat/completions",
            json=payload,
            headers=headers,
            timeout=self._timeout,
        )


def _serialize_message(message: ChatMessage) -> dict[str, Any]:
    payload: dict[str, Any] = {"role": message.role}
    if message.role == "assistant":
        payload["content"] = message.content or None
        if message.tool_calls:
            payload["tool_calls"] = [
                {
                    "id": call.id,
                    "type": "function",
                    "function": {
                        "name": call.name,
                        "arguments": json.dumps(
                            call.arguments, ensure_ascii=False
                        ),
                    },
                }
                for call in message.tool_calls
            ]
    else:
        payload["content"] = message.content or ""
        if message.role == "tool":
            payload["tool_call_id"] = message.tool_call_id
            if message.name:
                payload["name"] = message.name
    return payload


def create_chat_model(settings: Settings) -> OpenAICompatibleChatModel:
    """Build the configured chat model adapter from application settings."""
    provider = settings.llm_provider.strip().lower()
    if provider in {"openai", "openai-compatible", "api", "vllm", "ollama"}:
        return OpenAICompatibleChatModel(
            settings.llm_model,
            api_base=settings.llm_api_base,
            api_key=settings.llm_api_key,
            timeout_seconds=settings.llm_timeout_seconds,
            temperature=settings.llm_temperature,
        )
    raise ValueError(
        f"unsupported LLM_PROVIDER {settings.llm_provider!r}; expected 'openai'"
    )
