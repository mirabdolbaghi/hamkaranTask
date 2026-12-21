from __future__ import annotations

import json

import httpx
import pytest

from erp.application.agent.dto import ChatMessage, ToolDefinition
from erp.infrastructure.agent.llm import (
    OpenAICompatibleChatModel,
    create_chat_model,
)
from erp.infrastructure.config import Settings


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "database_url": "postgresql://unused",
        "session_cookie_name": "erp_session",
        "session_ttl_hours": 12,
        "cookie_secure": False,
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def test_chat_model_sends_tools_and_parses_tool_calls() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "call_1",
                                    "type": "function",
                                    "function": {
                                        "name": "search_knowledge_base",
                                        "arguments": '{"question": "تخفیف"}',
                                    },
                                }
                            ],
                        }
                    }
                ]
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    model = OpenAICompatibleChatModel(
        "gpt-test",
        api_base="https://api.example.com/v1/",
        api_key="secret",
        temperature=0.2,
        client=client,
    )
    tool = ToolDefinition(
        name="search_knowledge_base",
        description="Search knowledge",
        parameters={"type": "object", "properties": {}},
    )

    turn = model.complete(
        [ChatMessage(role="user", content="سلام")],
        [tool],
    )

    assert turn.content == ""
    assert len(turn.tool_calls) == 1
    assert turn.tool_calls[0].name == "search_knowledge_base"
    assert turn.tool_calls[0].arguments == {"question": "تخفیف"}
    assert turn.tool_calls[0].id == "call_1"
    payload = json.loads(requests[0].content)
    assert str(requests[0].url) == "https://api.example.com/v1/chat/completions"
    assert requests[0].headers["Authorization"] == "Bearer secret"
    assert payload["model"] == "gpt-test"
    assert payload["temperature"] == 0.2
    assert payload["tool_choice"] == "auto"
    assert payload["tools"][0]["function"]["name"] == "search_knowledge_base"


def test_chat_model_reports_api_errors_and_invalid_arguments() -> None:
    def error_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="boom")

    client = httpx.Client(transport=httpx.MockTransport(error_handler))
    model = OpenAICompatibleChatModel(
        "gpt-test",
        api_base="https://api.example.com/v1",
        client=client,
    )
    with pytest.raises(RuntimeError, match="500"):
        model.complete([ChatMessage(role="user", content="x")], [])

    def invalid_args_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "tool_calls": [
                                {
                                    "id": "call_bad",
                                    "function": {
                                        "name": "tool",
                                        "arguments": "not-json",
                                    },
                                }
                            ]
                        }
                    }
                ]
            },
        )

    bad_client = httpx.Client(transport=httpx.MockTransport(invalid_args_handler))
    bad_model = OpenAICompatibleChatModel(
        "gpt-test",
        api_base="https://api.example.com/v1",
        client=bad_client,
    )
    with pytest.raises(RuntimeError, match="invalid JSON"):
        bad_model.complete([ChatMessage(role="user", content="x")], [])


def test_create_chat_model_uses_settings_and_rejects_unknown_provider() -> None:
    model = create_chat_model(
        _settings(
            llm_provider="openai",
            llm_model="gpt-test",
            llm_api_base="https://api.example.com/v1",
            llm_api_key="key",
        )
    )
    assert isinstance(model, OpenAICompatibleChatModel)
    assert model.model_name == "gpt-test"
    model.close()

    with pytest.raises(ValueError, match="unsupported LLM_PROVIDER"):
        create_chat_model(_settings(llm_provider="unknown"))
