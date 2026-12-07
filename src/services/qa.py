"""Question answering over an indexed repository. Reuses the existing retriever."""

from __future__ import annotations

import logging
from pathlib import Path

from src.retrieval.symbol_index import SymbolIndex
from src.services.retrieval_runtime import load_chunks, open_retriever
from src.services.settings import get_settings
from src.synthesis.llm import explanation_available, synthesize_answer

logger = logging.getLogger(__name__)


def answer_question(
    question: str,
    persist_dir: Path,
    *,
    top_k: int | None = None,
    explain: bool = True,
) -> dict:
    settings = get_settings()
    top_k = top_k or int(settings["top_k"])
    chunks = load_chunks(persist_dir)
    if not chunks:
        return {
            "answer": "This index does not contain any supported source files yet.",
            "retrieval_strategy": "none",
            "note": "The chunk cache is empty.",
            "chunks": [],
            "ai_explanation": False,
        }

    retriever, note = open_retriever(persist_dir, chunks)
    if retriever is None:
        symbol_index = SymbolIndex(chunks)
        hits = symbol_index.search(question, n_results=top_k)
        result_chunks = [{**hit, "score": hit.get("bm25_score", 0)} for hit in hits]
        strategy = "keyword"
    else:
        result = retriever.retrieve(question, top_k=top_k)
        result_chunks = result.chunks
        strategy = result.query_type
        note = result.note

    if not explain or not explanation_available():
        summaries = []
        for index, chunk in enumerate(result_chunks, 1):
            meta = chunk["metadata"]
            summaries.append(
                f"**Chunk {index}**: `{meta['file_path']}:{meta['start_line']}-{meta['end_line']}` "
                f"(`{meta.get('symbol_path', '')}`)\n```\n{chunk['code'][:1200]}\n```"
            )
        answer = (
            f"Retrieved **{len(result_chunks)}** chunks using the **{strategy}** strategy. {note}"
            + "\n\n" + "\n\n".join(summaries)
        )
        ai_explanation = False
    else:
        try:
            answer = synthesize_answer(question, result_chunks)
            ai_explanation = True
        except Exception:
            logger.exception("Chat explanation failed")
            summaries = []
            for index, chunk in enumerate(result_chunks, 1):
                meta = chunk["metadata"]
                summaries.append(
                    f"**Chunk {index}**: `{meta['file_path']}:{meta['start_line']}-{meta['end_line']}` "
                    f"(`{meta.get('symbol_path', '')}`)\n```\n{chunk['code'][:1200]}\n```"
                )
            answer = (
                f"AI explanation unavailable. Retrieved **{len(result_chunks)}** chunks using the **{strategy}** strategy.\n\n"
                + "\n\n".join(summaries)
            )
            ai_explanation = False

    return {
        "answer": answer,
        "retrieval_strategy": strategy,
        "note": note,
        "chunks": result_chunks,
        "ai_explanation": ai_explanation,
    }
