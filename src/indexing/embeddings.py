"""Local sentence-transformer embeddings for code retrieval."""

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
        # Newer sentence-transformers renamed this method; prefer the new name.
        get_dim = getattr(self._model, "get_embedding_dimension", None) or self._model.get_sentence_embedding_dimension
        self._dim = get_dim()

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = self._model.encode(texts, show_progress_bar=False, normalize_embeddings=True)
        return vectors.tolist()

    @property
    def dimension(self) -> int:
        return self._dim


_BACKEND_CACHE: dict[tuple[str, str], EmbeddingBackend] = {}


def get_embedding_backend() -> EmbeddingBackend:
    """
    Build the local sentence-transformers embedding backend.

    Only the local backend is supported. The model name comes from the
    settings saved by the web UI, else LOCAL_EMBEDDING_MODEL in the environment.
    """
    try:
        from dotenv import load_dotenv

        load_dotenv()
    except Exception:
        pass

    local_model = os.getenv("LOCAL_EMBEDDING_MODEL", "all-MiniLM-L6-v2")
    try:
        from src.services.settings import get_settings

        settings = get_settings()
        if settings.get("local_embedding_model"):
            local_model = str(settings["local_embedding_model"])
    except Exception:
        pass

    cache_key = ("local", local_model)
    cached = _BACKEND_CACHE.get(cache_key)
    if cached is not None:
        return cached

    instance = LocalEmbeddingBackend(model_name=local_model)
    _BACKEND_CACHE[cache_key] = instance
    return instance


def clear_embedding_cache() -> None:
    _BACKEND_CACHE.clear()
