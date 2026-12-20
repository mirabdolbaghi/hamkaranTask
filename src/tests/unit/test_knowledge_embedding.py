from __future__ import annotations

import json

import httpx
import pytest

from erp.infrastructure.config import Settings
from erp.infrastructure.knowledge.embedding import (
    OpenAICompatibleEmbedder,
    create_text_embedder,
)


def test_openai_compatible_embedder_posts_batches_and_preserves_order() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        payload = json.loads(request.content.decode("utf-8"))
        # Return vectors out of order to verify index-based sorting.
        data = [
            {"index": index, "embedding": [float(index + 1), 0.0, 0.0, 0.0]}
            for index in range(len(payload["input"]))
        ]
        return httpx.Response(200, json={"data": list(reversed(data))})

    client = httpx.Client(transport=httpx.MockTransport(handler))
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
    assert len(requests) == 2
    first = requests[0]
    assert str(first.url) == "https://api.example.com/v1/embeddings"
    assert first.headers["Authorization"] == "Bearer secret-key"
    first_payload = json.loads(first.content)
    assert first_payload == {
        "model": "text-embedding-3-small",
        "input": ["one", "two"],
        "dimensions": 4,
    }


def test_openai_compatible_embedder_retries_without_dimensions_on_400() -> None:
    payloads: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content.decode("utf-8"))
        payloads.append(payload)
        if "dimensions" in payload:
            return httpx.Response(400, text="unknown parameter: dimensions")
        return httpx.Response(
            200, json={"data": [{"index": 0, "embedding": [2.0, 0.0, 0.0]}]}
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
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
    def error_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, text="invalid api key")

    error_client = httpx.Client(transport=httpx.MockTransport(error_handler))
    embedder = OpenAICompatibleEmbedder(
        "text-embedding-3-small", 
            dimensions=3, 
            client=error_client,
            api_base="https://api.example.com/v1",
            api_key="key",
    )
    with pytest.raises(RuntimeError, match="401"):
        embedder.embed("hello")

    def wrong_dimensions(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"data": [{"index": 0, "embedding": [1.0, 0.0]}]}
        )

    mismatch_client = httpx.Client(
        transport=httpx.MockTransport(wrong_dimensions)
    )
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
            embedding_dimensions=768,
        )
    )

    assert isinstance(embedder, OpenAICompatibleEmbedder)
    assert embedder.dimensions == 768
    assert embedder.model_name == "text-embedding-3-small"
    embedder.close()


def test_create_text_embedder_rejects_unknown_provider() -> None:
    with pytest.raises(ValueError, match="unsupported EMBEDDING_PROVIDER"):
        create_text_embedder(_settings(embedding_provider="unknown"))
