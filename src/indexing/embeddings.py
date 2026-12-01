"""
Pluggable embedding backends.

Two implementations are provided:
  - LocalEmbeddingBackend: runs a sentence-transformers model locally, free,
    no API key required. Default backend.
  - OpenAIEmbeddingBackend: uses OpenAI's embedding API, for higher quality
    at the cost of an API key + per-call cost.

Swap backends via the EMBEDDING_BACKEND env var (see .env.example).
"""

from __future__ import annotations

import os
from abc import ABC, abstractmethod


class EmbeddingBackend(ABC):
    @abstractmethod
    def embed(self, texts: list[str]) -> list[list[float]]:
        """Return one embedding vector per input text."""
        raise NotImplementedError

    @property
    @abstractmethod
    def dimension(self) -> int:
        raise NotImplementedError


class LocalEmbeddingBackend(EmbeddingBackend):
    """
    Local, free embedding model via sentence-transformers.
    Default model: 'all-MiniLM-L6-v2' (fast, 384-dim, good baseline).
    For better code-retrieval quality, swap in a code-tuned model such as
    'flax-sentence-embeddings/st-codesearch-distilroberta-base'.
    """

    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        from sentence_transformers import SentenceTransformer  # imported lazily
        self._model = SentenceTransformer(model_name)
        self._dim = self._model.get_sentence_embedding_dimension()

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = self._model.encode(texts, show_progress_bar=False, normalize_embeddings=True)
        return vectors.tolist()

    @property
    def dimension(self) -> int:
        return self._dim


class OpenAIEmbeddingBackend(EmbeddingBackend):
    """Uses OpenAI's embedding API. Requires OPENAI_API_KEY to be set."""

    def __init__(self, model_name: str = "text-embedding-3-small"):
        from openai import OpenAI  # imported lazily
        self._client = OpenAI()
        self._model_name = model_name
        self._dim = 1536 if "small" in model_name else 3072

    def embed(self, texts: list[str]) -> list[list[float]]:
        response = self._client.embeddings.create(model=self._model_name, input=texts)
        return [d.embedding for d in response.data]

    @property
    def dimension(self) -> int:
        return self._dim


_BACKEND_CACHE: dict[tuple[str, str], EmbeddingBackend] = {}


def get_embedding_backend() -> EmbeddingBackend:
    """
    Build the configured embedding backend.

    Settings saved by the web UI override the environment when they are
    non-empty. API keys always come from the environment.
    """
    try:
        from dotenv import load_dotenv

        load_dotenv()
    except Exception:
        pass

    backend = os.getenv("EMBEDDING_BACKEND", "local").lower()
    local_model = os.getenv("LOCAL_EMBEDDING_MODEL", "all-MiniLM-L6-v2")
    openai_model = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
    try:
        from src.services.settings import get_settings

        settings = get_settings()
        if settings.get("embedding_backend"):
            backend = str(settings["embedding_backend"]).lower()
        if settings.get("local_embedding_model"):
            local_model = str(settings["local_embedding_model"])
        if settings.get("openai_embedding_model"):
            openai_model = str(settings["openai_embedding_model"])
    except Exception:
        pass

    cache_key = (backend, openai_model if backend == "openai" else local_model)
    cached = _BACKEND_CACHE.get(cache_key)
    if cached is not None:
        return cached

    if backend == "openai":
        instance: EmbeddingBackend = OpenAIEmbeddingBackend(model_name=openai_model)
    else:
        instance = LocalEmbeddingBackend(model_name=local_model)
    _BACKEND_CACHE[cache_key] = instance
    return instance


def clear_embedding_cache() -> None:
    _BACKEND_CACHE.clear()
