from __future__ import annotations

import json
from collections.abc import Callable

import pytest
import requests

from erp.infrastructure.config import Settings
from erp.infrastructure.knowledge.embedding import (
    HashTextEmbedder,
    OpenAICompatibleEmbedder,
    create_text_embedder,
)


def _json_bytes(value: object) -> bytes:
    return json.dumps(value).encode("utf-8")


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


def test_openai_compatible_embedder_posts_batches_and_preserves_order() -> None:
    sent_requests: list[requests.PreparedRequest] = []

    def handler(request: requests.PreparedRequest) -> requests.Response:
        sent_requests.append(request)
        payload = json.loads(request.body.decode("utf-8"))
        # Return vectors out of order to verify index-based sorting.
        data = [
            {"index": index, "embedding": [float(index + 1), 0.0, 0.0, 0.0]}
            for index in range(len(payload["input"]))
        ]
        return _response(200, json={"data": list(reversed(data))})

    client = _session(handler)
    embedder = OpenAICompatibleEmbedder(
        "text-embedding-3-small",
        api_base="https://api.example.com/v1/",
        api_key="secret-key",
        dimensions=4,
        batch_size=2,
        client=client,
    )

    vectors = embedder.embed_documents(["one", "two", "three"])

    assert vectors == [
        [1.0, 0.0, 0.0, 0.0],
        [1.0, 0.0, 0.0, 0.0],
        [1.0, 0.0, 0.0, 0.0],
    ]
    assert len(sent_requests) == 2
    first = sent_requests[0]
    assert str(first.url) == "https://api.example.com/v1/embeddings"
    assert first.headers["Authorization"] == "Bearer secret-key"
    first_payload = json.loads(first.body)
    assert first_payload == {
        "model": "text-embedding-3-small",
        "input": ["one", "two"],
        "dimensions": 4,
    }


def test_openai_compatible_embedder_retries_without_dimensions_on_400() -> None:
    payloads: list[dict[str, object]] = []

    def handler(request: requests.PreparedRequest) -> requests.Response:
        payload = json.loads(request.body.decode("utf-8"))
        payloads.append(payload)
        if "dimensions" in payload:
            return _response(400, text="unknown parameter: dimensions")
        return _response(
            200, json={"data": [{"index": 0, "embedding": [2.0, 0.0, 0.0]}]}
        )

    client = _session(handler)
    embedder = OpenAICompatibleEmbedder(
        "custom-embedding-model",
            api_base="https://api.example.com/v1",
            api_key="key",
            dimensions=3,
            client=client,
    )

    assert embedder.embed_query("hello") == [1.0, 0.0, 0.0]
    assert "dimensions" in payloads[0]
    assert "dimensions" not in payloads[1]


def test_openai_compatible_embedder_reports_api_errors_and_dimension_mismatch() -> None:
    def error_handler(request: requests.PreparedRequest) -> requests.Response:
        return _response(401, text="invalid api key")

    error_client = _session(error_handler)
    embedder = OpenAICompatibleEmbedder(
        "text-embedding-3-small", 
            dimensions=3, 
            client=error_client,
            api_base="https://api.example.com/v1",
            api_key="key",
    )
    with pytest.raises(RuntimeError, match="401"):
        embedder.embed("hello")

    def wrong_dimensions(request: requests.PreparedRequest) -> requests.Response:
        return _response(
            200, json={"data": [{"index": 0, "embedding": [1.0, 0.0]}]}
        )

    mismatch_client = _session(wrong_dimensions)
    mismatch = OpenAICompatibleEmbedder(
        "text-embedding-3-small", 
            dimensions=3, 
            client=mismatch_client,
            api_base="https://api.example.com/v1",
            api_key="key",
    )
    with pytest.raises(ValueError, match="2-dimensional embedding"):
        mismatch.embed("hello")


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "database_url": "postgresql://unused",
        "session_cookie_name": "erp_session",
        "session_ttl_hours": 12,
        "cookie_secure": False,
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def test_create_text_embedder_selects_openai_compatible_by_default() -> None:
    embedder = create_text_embedder(_settings())

    assert isinstance(embedder, OpenAICompatibleEmbedder)
    assert embedder.model_name == "text-embedding-3-small"
    embedder.close()


def test_create_text_embedder_selects_openai_compatible_backend() -> None:
    embedder = create_text_embedder(
        _settings(
            embedding_provider="openai",
            embedding_model="text-embedding-3-small",
            embedding_api_base="https://api.example.com/v1",
            embedding_api_key="key",
            embedding_dimensions=1536 ,
        )
    )

    assert isinstance(embedder, OpenAICompatibleEmbedder)
    assert embedder.dimensions == 1536 
    assert embedder.model_name == "text-embedding-3-small"
    embedder.close()


def test_create_text_embedder_selects_hash_backend_for_offline_tests() -> None:
    embedder = create_text_embedder(
        _settings(embedding_provider="hash", embedding_dimensions=16)
    )

    assert isinstance(embedder, HashTextEmbedder)
    assert embedder.dimensions == 16
    vector = embedder.embed("سقف تخفیف مشتری طلایی")
    assert len(vector) == 16
    assert abs(sum(value * value for value in vector) ** 0.5 - 1.0) < 1e-9
    assert vector == embedder.embed("سقف تخفیف مشتری طلایی")
    assert embedder.embed_documents(["a", "b"]) == [
        embedder.embed_query("a"),
        embedder.embed_query("b"),
    ]


def test_hash_backend_accepts_mock_alias() -> None:
    embedder = create_text_embedder(
        _settings(embedding_provider="mock", embedding_dimensions=8)
    )

    assert isinstance(embedder, HashTextEmbedder)
    assert embedder.dimensions == 8


def test_create_text_embedder_rejects_unknown_provider() -> None:
    with pytest.raises(ValueError, match="unsupported EMBEDDING_PROVIDER"):
        create_text_embedder(_settings(embedding_provider="unknown"))
