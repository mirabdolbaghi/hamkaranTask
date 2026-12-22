from __future__ import annotations

import json
from collections.abc import Callable

import pytest
import requests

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


def _response(
    status_code: int,
    *,
    json: object | None = None,
    text: str | None = None,
) -> requests.Response:
    response = requests.Response()
    response.status_code = status_code
    response.reason = ""
    response.encoding = "utf-8"
    if json is not None:
        response._content = _json_bytes(json)
        response.headers["Content-Type"] = "application/json"
    elif text is not None:
        response._content = text.encode("utf-8")
    else:
        response._content = b""
    return response


def _json_bytes(value: object) -> bytes:
    return json.dumps(value).encode("utf-8")


def _session(
    handler: Callable[[requests.PreparedRequest], requests.Response],
) -> requests.Session:
    session = requests.Session()

    def request(method: str, url: str, **kwargs: object) -> requests.Response:
        kwargs.pop("timeout", None)
        prepared = session.prepare_request(requests.Request(method, url, **kwargs))
        response = handler(prepared)
        response.request = prepared
        response.url = prepared.url
        return response

    session.request = request  # type: ignore[method-assign]
    return session


def test_chat_model_sends_tools_and_parses_tool_calls() -> None:
    sent_requests: list[requests.PreparedRequest] = []

    def handler(request: requests.PreparedRequest) -> requests.Response:
        sent_requests.append(request)
        return _response(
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

    client = _session(handler)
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
    payload = json.loads(sent_requests[0].body)
    assert str(sent_requests[0].url) == "https://api.example.com/v1/chat/completions"
    assert sent_requests[0].headers["Authorization"] == "Bearer secret"
    assert payload["model"] == "gpt-test"
    assert payload["temperature"] == 0.2
    assert payload["tool_choice"] == "auto"
    assert payload["tools"][0]["function"]["name"] == "search_knowledge_base"


def test_chat_model_reports_api_errors_and_invalid_arguments() -> None:
    def error_handler(request: requests.PreparedRequest) -> requests.Response:
        return _response(500, text="boom")

    client = _session(error_handler)
    model = OpenAICompatibleChatModel(
        "gpt-test",
        api_base="https://api.example.com/v1",
        client=client,
    )
    with pytest.raises(RuntimeError, match="500"):
        model.complete([ChatMessage(role="user", content="x")], [])

    def invalid_args_handler(request: requests.PreparedRequest) -> requests.Response:
        return _response(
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

    bad_client = _session(invalid_args_handler)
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
