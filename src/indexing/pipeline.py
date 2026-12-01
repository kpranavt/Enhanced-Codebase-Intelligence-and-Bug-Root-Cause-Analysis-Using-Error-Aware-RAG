"""
End-to-end indexing pipeline: repo -> source files -> structural chunks ->
call graph -> embeddings -> vector store.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable

from src.ingestion.repo_loader import iter_source_files
from src.parsing.call_graph import build_call_graph
from src.parsing.chunker import CodeChunk, chunk_file

logger = logging.getLogger(__name__)
CHUNKS_CACHE_NAME = "chunks.pkl"


class IndexCancelled(Exception):
    """Raised when indexing is cancelled before the new index is saved."""


def build_index(
    repo_root: Path,
    repo_name: str,
    persist_dir: str,
    on_progress: Callable[[int, int, str], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> tuple[object | None, list[CodeChunk]]:
    if not repo_root.exists() or not repo_root.is_dir():
        raise FileNotFoundError(f"Repository directory does not exist: {repo_root}")

    source_files = iter_source_files(repo_root, repo_name)
    print(f"Found {len(source_files)} source files to index.")
    if on_progress:
        on_progress(len(source_files), 0, "parsing")

    all_chunks: list[CodeChunk] = []
    for sf in source_files:
        if should_cancel and should_cancel():
            raise IndexCancelled("Indexing cancelled by user")
        try:
            text = sf.absolute_path.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            print(f"  skip {sf.file_path}: {e}")
            continue
        chunks = chunk_file(repo_name, sf.file_path, text)
        all_chunks.extend(chunks)
        if on_progress:
            on_progress(len(source_files), len(all_chunks), "parsing")

    print(f"Produced {len(all_chunks)} structural chunks.")
    if should_cancel and should_cancel():
        raise IndexCancelled("Indexing cancelled by user")

    build_call_graph(all_chunks)
    if on_progress:
        on_progress(len(source_files), len(all_chunks), "embedding")

    store = None
    try:
        from src.indexing.embeddings import get_embedding_backend
        from src.indexing.vector_store import VectorStore

        embedder = get_embedding_backend()
        store = VectorStore(persist_dir=persist_dir, embedding_backend=embedder)
        # Replace any previous collection so removed files do not stay searchable.
        store.reset()
        if all_chunks:
            store.upsert_chunks(all_chunks)
        print(f"Indexed {store.count()} chunks into vector store at '{persist_dir}'.")
    except Exception as exc:
        logger.warning("Vector embedding step skipped (%s); saving AST/BM25 chunk cache only.", exc)

    cache_path = Path(persist_dir) / CHUNKS_CACHE_NAME
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    _write_chunks_cache(cache_path, all_chunks)
    if on_progress:
        on_progress(len(source_files), len(all_chunks), "saving")

    return store, all_chunks


def _write_chunks_cache(cache_path: Path, chunks: list[CodeChunk]) -> None:
    import pickle

    with open(cache_path, "wb") as f:
        pickle.dump(chunks, f)
