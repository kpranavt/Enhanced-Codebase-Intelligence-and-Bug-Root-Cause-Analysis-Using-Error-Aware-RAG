"""Question answering over an indexed repository. Reuses the existing retriever."""

from __future__ import annotations

import os
from pathlib import Path

from src.retrieval.symbol_index import SymbolIndex
from src.services.retrieval_runtime import load_chunks, open_retriever
from src.services.settings import get_settings
from src.synthesis.llm import resolve_llm_provider, synthesize_answer


def answer_question(
    question: str,
    persist_dir: Path,
    *,
    top_k: int | None = None,
    no_llm: bool = False,
    model: str | None = None,
) -> dict:
    settings = get_settings()
    top_k = top_k or int(settings["top_k"])
    model = model or settings["llm_model"]
    provider = str(settings.get("llm_provider") or "")
    chunks = load_chunks(persist_dir)
    if not chunks:
        return {
            "answer": "This index does not contain any supported source files yet.",
            "retrieval_strategy": "none",
            "note": "The chunk cache is empty.",
            "chunks": [],
            "llm_used": False,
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

    active_provider = resolve_llm_provider(provider=provider, model=model)
    if no_llm or active_provider is None:
        notice = ""
        if active_provider is None and not no_llm:
            notice = (
                "\n\nNo LLM API key (ANTHROPIC_API_KEY or OPENAI_API_KEY) is configured, "
                "so retrieved code evidence is shown below without synthesized prose."
            )
        summaries = []
        for index, chunk in enumerate(result_chunks, 1):
            meta = chunk["metadata"]
            summaries.append(
                f"**Chunk {index}**: `{meta['file_path']}:{meta['start_line']}-{meta['end_line']}` "
                f"(`{meta.get('symbol_path', '')}`)\n```\n{chunk['code'][:1200]}\n```"
            )
        answer = (
            f"Retrieved **{len(result_chunks)}** chunks using the **{strategy}** strategy. {note}"
            f"{notice}\n\n" + "\n\n".join(summaries)
        )
        llm_used = False
    else:
        try:
            answer = synthesize_answer(
                question,
                result_chunks,
                model=model,
                temperature=float(settings["temperature"]),
                max_tokens=int(settings["max_tokens"]),
                provider=active_provider,
            )
            llm_used = True
        except Exception as exc:
            summaries = []
            for index, chunk in enumerate(result_chunks, 1):
                meta = chunk["metadata"]
                summaries.append(
                    f"**Chunk {index}**: `{meta['file_path']}:{meta['start_line']}-{meta['end_line']}` "
                    f"(`{meta.get('symbol_path', '')}`)\n```\n{chunk['code'][:1200]}\n```"
                )
            answer = (
                f"LLM synthesis failed ({exc}). Retrieved **{len(result_chunks)}** chunks using the **{strategy}** strategy.\n\n"
                + "\n\n".join(summaries)
            )
            llm_used = False

    return {
        "answer": answer,
        "retrieval_strategy": strategy,
        "note": note,
        "chunks": result_chunks,
        "llm_used": llm_used,
    }
