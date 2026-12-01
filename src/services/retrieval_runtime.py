"""Load a saved chunk cache and open semantic retrieval when it is available."""

from __future__ import annotations

import logging
import pickle
from pathlib import Path

from src.indexing.pipeline import CHUNKS_CACHE_NAME
from src.parsing.chunker import CodeChunk
from src.retrieval.retriever import HybridRetriever
from src.retrieval.symbol_index import SymbolIndex

logger = logging.getLogger(__name__)

_CHUNK_CACHE: dict[tuple[str, float], list[CodeChunk]] = {}


def chunks_cache_path(persist_dir: Path) -> Path:
    return persist_dir / CHUNKS_CACHE_NAME


def load_chunks(persist_dir: Path) -> list[CodeChunk]:
    path = chunks_cache_path(persist_dir)
    if not path.exists():
        raise FileNotFoundError(f"No index found at {persist_dir}")
    key = (str(path.resolve()), path.stat().st_mtime)
    cached = _CHUNK_CACHE.get(key)
    if cached is not None:
        return cached
    with open(path, "rb") as handle:
        chunks = pickle.load(handle)
    if not isinstance(chunks, list):
        raise ValueError("Chunk cache is not a list")
    _CHUNK_CACHE.clear()
    _CHUNK_CACHE[key] = chunks
    return chunks


def open_retriever(persist_dir: Path, chunks: list[CodeChunk]) -> tuple[HybridRetriever | None, str]:
    """
    Return the existing hybrid retriever, or (None, reason) when embeddings
    or the vector index cannot be opened. Callers keep working with BM25,
    symbols, and stack-trace matches.
    """
    if not chunks:
        return None, "The index has no chunks, so semantic search was skipped."
    try:
        from src.indexing.embeddings import get_embedding_backend
        from src.indexing.vector_store import VectorStore

        embedder = get_embedding_backend()
        store = VectorStore(persist_dir=str(persist_dir), embedding_backend=embedder)
        if store.count() == 0:
            return None, "The vector index is empty. Retrieval used keywords, symbols, and stack traces."
        return HybridRetriever(store, SymbolIndex(chunks)), "Hybrid semantic retrieval is available."
    except Exception as exc:
        logger.warning("Semantic retrieval unavailable: %s", exc)
        return None, f"Semantic retrieval is unavailable ({exc}). Retrieval used keywords, symbols, and stack traces."
