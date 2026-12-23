"""Text embedding adapter for the knowledge vector store.

``OpenAICompatibleEmbedder`` supports any HTTP API that implements the OpenAI
``/v1/embeddings`` contract, including OpenAI itself, Azure OpenAI gateways,
Ollama, vLLM and other OpenAI-compatible providers.

Returned vectors are L2-normalized 1536-dimensional vectors so they can share
the pgvector column and HNSW index.
"""

from __future__ import annotations

import hashlib
import math
import re
import unicodedata
from collections.abc import Sequence
from typing import Any

import requests

from erp.application.knowledge.dto import TextEmbedder
from erp.infrastructure.config import Settings






def _normalize(vector: Sequence[float]) -> list[float]:
    values = [float(value) for value in vector]
    norm = sum(value * value for value in values) ** 0.5
    if norm == 0.0:
        return values
    return [value / norm for value in values]


def _validate_dimensions(vector: Sequence[float], expected: int, source: str) -> None:
    actual = len(vector)
    if actual != expected:
        raise ValueError(
            f"{source} returned a {actual}-dimensional embedding, but "
            f"EMBEDDING_DIMENSIONS is {expected}. Use a model with {expected} "
            "dimensions or create a migration for a different vector size."
        )


class HashTextEmbedder(TextEmbedder):
    """Deterministic offline embedder for tests and the isolated test environment.

    Produces the same kind of L2-normalized, fixed-size vectors as the API
    adapter without making network calls. Token feature hashing keeps the
    semantic expectations of the knowledge fixtures while letting the test
    environment start and run without an embedding API key.
    """

    _token = re.compile(r"[^\W_]+", re.UNICODE)
    _stopwords = frozenset(
        {
            "و",
            "در",
            "به",
            "از",
            "که",
            "این",
            "را",
            "با",
            "برای",
            "است",
            "هست",
            "بود",
            "شد",
            "می",
            "نمی",
            "تا",
            "بر",
            "هم",
            "یا",
            "اگر",
            "اما",
            "هر",
            "چه",
            "چی",
            "کدام",
            "چند",
            "آیا",
            "شده",
            "بوده",
            "دارد",
            "دارند",
            "خود",
            "آن",
            "یک",
            "نه",
        }
    )

    def __init__(self, dimensions: int = 1536) -> None:
        if dimensions <= 0:
            raise ValueError("dimensions must be positive")
        self._dimensions = dimensions

    @property
    def dimensions(self) -> int:
        return self._dimensions

    def _normalize(self, text: str) -> str:
        value = unicodedata.normalize("NFKC", text).replace("\u200c", " ")
        return re.sub(r"\s+", " ", value).strip().lower()

    def _tokens(self, text: str) -> list[str]:
        return [
            token
            for token in self._token.findall(self._normalize(text))
            if token not in self._stopwords
        ]

    def embed(self, text: str) -> list[float]:
        return self.embed_query(text)

    def embed_query(self, text: str) -> list[float]:
        vector = [0.0] * self._dimensions
        for token in self._tokens(text):
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
            value = int.from_bytes(digest, "big")
            vector[value % self._dimensions] += 1.0 if (value >> 63) == 0 else -1.0
        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0.0:
            return vector
        return [value / norm for value in vector]

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [self.embed_query(text) for text in texts]


class OpenAICompatibleEmbedder(TextEmbedder):
    """Embedding client for OpenAI-compatible ``/embeddings`` APIs."""

    def __init__(
        self,
        model: str ,
        *,
        api_base: str ,
        api_key: str ,
        dimensions: int ,
        batch_size: int = 32,
        timeout_seconds: float = 30.0,
        client: requests.Session | None = None,
    ) -> None:
        if dimensions <= 0:
            raise ValueError("dimensions must be positive")
        if batch_size <= 0:
            raise ValueError("batch_size must be positive")
        self._model = model.strip()
        self._api_base = api_base.rstrip("/")
        self._api_key = api_key.strip()
        self._dimensions = dimensions
        self._batch_size = batch_size
        self._timeout = timeout_seconds
        self._client = client or requests.Session()
        self._owns_client = client is None

    @property
    def dimensions(self) -> int:
        return self._dimensions

    @property
    def model_name(self) -> str:
        return self._model

    def embed(self, text: str) -> list[float]:
        return self.embed_query(text)

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self._batch_size):
            vectors.extend(self._embed_batch(list(texts[start : start + self._batch_size])))
        return vectors

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> OpenAICompatibleEmbedder:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def _embed_batch(self, texts: list[str]) -> list[list[float]]:
        payload: dict[str, Any] = {
            "model": self._model,
            "input": texts,
            "dimensions": self._dimensions,
        }

        response = self._post(payload)
        if response.status_code == 400 and "dimensions" in payload:
            # Some OpenAI-compatible servers reject the OpenAI-only
            # ``dimensions`` parameter. Retry without it and validate the
            # returned size below.
            fallback = {key: value for key, value in payload.items() if key != "dimensions"}
            response = self._post(fallback)

        try:
            response.raise_for_status()
        except requests.HTTPError as exc:
            detail = exc.response.text[:500]
            raise RuntimeError(
                f"embedding API request failed with {exc.response.status_code}: {detail}"
            ) from exc

        body = response.json()
        data = body.get("data")
        if not isinstance(data, list):
            raise RuntimeError("embedding API response does not contain a 'data' list")

        ordered: list[tuple[int, list[float]]] = []
        for item in data:
            if not isinstance(item, dict) or "embedding" not in item:
                raise RuntimeError("embedding API response contains an invalid item")
            index = int(item.get("index", len(ordered)))
            ordered.append((index, _normalize(item["embedding"])))
        ordered.sort(key=lambda pair: pair[0])

        vectors = [vector for _, vector in ordered]
        if len(vectors) != len(texts):
            raise RuntimeError(
                f"embedding API returned {len(vectors)} vectors for {len(texts)} inputs"
            )
        for vector in vectors:
            _validate_dimensions(vector, self._dimensions, self._model)
        return vectors

    def _post(self, payload: dict[str, Any]) -> requests.Response:
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return self._client.post(
            f"{self._api_base}/embeddings",
            json=payload,
            headers=headers,
            timeout=self._timeout,
        )


def create_text_embedder(settings: Settings) -> TextEmbedder:
    """Build the configured embedding adapter from application settings."""
    provider = settings.embedding_provider.strip().lower()
    if provider in {"openai", "openai-compatible", "api"}:
        return OpenAICompatibleEmbedder(
            settings.embedding_model,
            api_base=settings.embedding_api_base,
            api_key=settings.embedding_api_key,
            dimensions=settings.embedding_dimensions,
            batch_size=settings.embedding_batch_size,
            timeout_seconds=settings.embedding_timeout_seconds,
        )
    if provider in {"hash", "mock", "offline"}:
        return HashTextEmbedder(dimensions=settings.embedding_dimensions)
    raise ValueError(
        f"unsupported EMBEDDING_PROVIDER {settings.embedding_provider!r}; "
        "expected 'openai' or 'hash'"
    )
