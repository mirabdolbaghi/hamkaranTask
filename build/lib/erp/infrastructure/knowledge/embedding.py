"""Text embedding adapters for the knowledge vector store.

Two backends are supported:

* ``huggingface``: a local Sentence Transformers model. The model is loaded
  lazily so importing the application (and running the test suite) does not
  require downloading model weights.
* ``openai``: any HTTP API that implements the OpenAI ``/v1/embeddings``
  contract, including OpenAI itself, Azure OpenAI gateways, Ollama, vLLM and
  other OpenAI-compatible providers.

Both adapters return L2-normalized 768-dimensional vectors so they can share
the same pgvector column and HNSW index.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import httpx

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


class HuggingFaceEmbedder(TextEmbedder):
    """Local Sentence Transformers embedder with lazy model loading.

    For ``intfloat/multilingual-e5-*`` models the recommended ``query:`` and
    ``passage:`` prefixes are applied automatically. Other models are embedded
    without prefixes.
    """

    def __init__(
        self,
        model_name: str ,
        *,
        dimensions: int ,
        device: str = "cpu",
        batch_size: int = 32,
    ) -> None:
        if dimensions <= 0:
            raise ValueError("dimensions must be positive")
        if batch_size <= 0:
            raise ValueError("batch_size must be positive")
        self._model_name = model_name
        self._dimensions = dimensions
        self._device = device
        self._batch_size = batch_size
        self._model: Any | None = None

    @property
    def dimensions(self) -> int:
        return self._dimensions

    @property
    def model_name(self) -> str:
        return self._model_name

    def embed(self, text: str) -> list[float]:
        return self.embed_query(text)

    def embed_query(self, text: str) -> list[float]:
        return self._encode([text])[0]

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return self._encode(texts)

    def _load_model(self) -> Any:
        if self._model is not None:
            return self._model
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:  # pragma: no cover - depends on optional extra
            raise RuntimeError(
                "Hugging Face embeddings require the optional 'embeddings' "
                "dependencies. Install them with: pip install '.[embeddings]'"
            ) from exc

        model = SentenceTransformer(self._model_name, device=self._device)
        actual_dimensions = model.get_sentence_embedding_dimension()
        if actual_dimensions != self._dimensions:
            raise ValueError(
                f"model {self._model_name!r} produces {actual_dimensions}-dimensional "
                f"embeddings, but EMBEDDING_DIMENSIONS is {self._dimensions}. "
                f"Use a {self._dimensions}-dimensional model or create a new migration."
            )
        self._model = model
        return model

    def _encode(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self._load_model()
        vectors = model.encode(
            list(texts),
            batch_size=self._batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        result = [_normalize(vector) for vector in vectors]
        for vector in result:
            _validate_dimensions(vector, self._dimensions, self._model_name)
        return result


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
        client: httpx.Client | None = None,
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
        self._client = client or httpx.Client(timeout=timeout_seconds)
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
        except httpx.HTTPStatusError as exc:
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

    def _post(self, payload: dict[str, Any]) -> httpx.Response:
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return self._client.post(
            f"{self._api_base}/embeddings",
            json=payload,
            headers=headers,
        )


def create_text_embedder(settings: Settings) -> TextEmbedder:
    """Build the configured embedding adapter from application settings."""
    provider = settings.embedding_provider.strip().lower()
    if provider in {"huggingface", "hf", "local", "sentence-transformers"}:
        return HuggingFaceEmbedder(
            settings.embedding_model,
            dimensions=settings.embedding_dimensions,
            device=settings.embedding_device,
            batch_size=settings.embedding_batch_size,
        )
    if provider in {"openai", "openai-compatible", "api"}:
        return OpenAICompatibleEmbedder(
            settings.embedding_model,
            api_base=settings.embedding_api_base,
            api_key=settings.embedding_api_key,
            dimensions=settings.embedding_dimensions,
            batch_size=settings.embedding_batch_size,
            timeout_seconds=settings.embedding_timeout_seconds,
        )
    raise ValueError(
        f"unsupported EMBEDDING_PROVIDER {settings.embedding_provider!r}; "
        "expected 'huggingface' or 'openai'"
    )
