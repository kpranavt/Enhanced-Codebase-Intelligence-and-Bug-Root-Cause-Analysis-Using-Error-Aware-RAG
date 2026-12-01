"""Orchestrate parsing, retrieval, ranking, expansion, and the report."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

from src.diagnosis.error_parser import parse_bug
from src.diagnosis.expansion import expand_related
from src.diagnosis.models import BugInput
from src.diagnosis.query_enrichment import build_enriched_query
from src.diagnosis.ranker import rank_locations
from src.diagnosis.report import apply_llm_narrative, build_citations, build_report_fields, snippet
from src.diagnosis.report_llm import llm_available, synthesize_bug_narrative
from src.parsing.chunker import CodeChunk
from src.retrieval.symbol_index import SymbolIndex
from src.services.settings import get_settings

logger = logging.getLogger(__name__)


def analyze_bug(
    bug: BugInput,
    chunks: list[CodeChunk],
    *,
    retriever=None,
    use_llm: bool = True,
    retrieval_note: str | None = None,
    weights: dict | None = None,
) -> dict:
    settings = get_settings()
    parsed = parse_bug(bug)
    enriched = build_enriched_query(bug, parsed)
    candidates, note = _collect_candidates(
        chunks,
        parsed,
        enriched,
        retriever,
        top_k=int(settings["top_k"]),
    )
    if retrieval_note:
        note = f"{retrieval_note} {note}".strip()
    ranked = rank_locations(candidates, parsed, weights or settings["ranking_weights"])
    # Dependency expansion is context, not a new primary ranking.
    direct = [item for item in ranked if item.signals.get("dependency", 0) < 1 or item.signals["stack_trace"] or item.signals["symbol_match"]]
    if not direct:
        direct = ranked
    related_hits = expand_related(
        direct[:3],
        chunks,
        depth=int(settings["expansion_depth"]),
        max_functions=int(settings["max_related_functions"]),
    )
    fields = build_report_fields(bug, parsed, direct, related_hits, enriched, note)
    fields["related_evidence"] = _related_evidence(related_hits)
    _apply_budget(fields, int(settings["max_context_chunks"]), int(settings["max_context_tokens"]))
    fields["citations"] = build_citations(fields)

    stages = [
        "Parsed the bug report",
        "Built an enriched retrieval query",
        "Retrieved candidate chunks",
        "Ranked candidate locations",
        "Expanded callers and callees" if int(settings["expansion_depth"]) > 0 else "Skipped dependency expansion",
        "Composed the report from retrieved evidence",
    ]
    provider = str(settings.get("llm_provider") or "")
    model = str(settings["llm_model"])
    fields["llm_used"] = False
    if use_llm and llm_available(provider=provider, model=model) and direct:
        try:
            narrative = synthesize_bug_narrative(
                fields,
                model=model,
                temperature=float(settings["temperature"]),
                max_tokens=int(settings["max_tokens"]),
                provider=provider,
            )
            fields = apply_llm_narrative(fields, narrative, {item.chunk_id for item in direct})
            fields["llm_used"] = True
            stages.append("Asked the language model to explain the retrieved evidence")
        except Exception as exc:
            logger.exception("Bug-report synthesis failed")
            fields.setdefault("assumptions", []).append(f"Language model synthesis failed ({exc}). The ranking report is shown instead.")
            stages.append("Language model synthesis failed; kept the evidence report")
    elif use_llm and not llm_available(provider=provider, model=model):
        stages.append("Skipped language model synthesis because no LLM API key is configured")

    fields["stages"] = stages
    fields["id"] = uuid.uuid4().hex[:12]
    fields["title"] = bug.title
    fields["created_at"] = datetime.now(timezone.utc).isoformat()
    fields["weights"] = settings["ranking_weights"]
    return fields


def _collect_candidates(chunks, parsed, enriched: str, retriever, top_k: int) -> tuple[list[dict], str]:
    hits: dict[str, dict] = {}
    notes: list[str] = []
    symbol_index = SymbolIndex(chunks) if chunks else None

    if retriever is not None and enriched:
        result = retriever.retrieve(enriched, top_k=max(top_k, 8))
        for hit in result.chunks:
            _merge(hits, hit)
        notes.append(result.note)
    elif symbol_index is not None and enriched:
        for hit in symbol_index.search(enriched, n_results=max(top_k * 2, 8)):
            _merge(hits, hit)
        notes.append("Keyword search used the enriched query.")
    else:
        notes.append("No retrieval query could be built from the report.")

    if symbol_index is not None:
        for name in parsed.functions[:12]:
            for hit in symbol_index.exact_symbol_match(name):
                _merge(hits, hit)

    file_hits = []
    for chunk in chunks:
        path = chunk.file_path.replace("\\", "/")
        if _file_mentioned(path, parsed.files):
            file_hits.append(_from_chunk(chunk))
    file_hits.sort(key=lambda hit: (hit["metadata"]["symbol_name"].lower() not in {n.lower() for n in parsed.functions}, hit["metadata"]["start_line"]))
    for hit in file_hits[:40]:
        _merge(hits, hit)

    if not notes:
        notes.append("Retrieval combined symbol, file, and keyword matches.")
    return list(hits.values()), " ".join(notes)


def _from_chunk(chunk: CodeChunk) -> dict:
    return {"id": chunk.chunk_id, "code": chunk.code, "metadata": chunk.to_metadata()}


def _merge(hits: dict[str, dict], hit: dict) -> None:
    if not hit.get("id"):
        return
    current = hits.get(hit["id"])
    if current is None:
        hits[hit["id"]] = {
            "id": hit["id"],
            "code": hit.get("code") or "",
            "metadata": hit.get("metadata") or {},
            "distance": hit.get("distance"),
            "bm25_score": hit.get("bm25_score"),
        }
        return
    if hit.get("distance") is not None and (current.get("distance") is None or hit["distance"] < current["distance"]):
        current["distance"] = hit["distance"]
    score = hit.get("bm25_score")
    if isinstance(score, (int, float)) and (current.get("bm25_score") is None or score > current["bm25_score"]):
        current["bm25_score"] = score


def _file_mentioned(file_path: str, files: list[str]) -> bool:
    normalized = file_path.replace("\\", "/").lower()
    base = normalized.split("/")[-1]
    for candidate in files:
        other = candidate.replace("\\", "/").lower().lstrip("./")
        if not other:
            continue
        if "/" in other:
            if normalized == other or normalized.endswith("/" + other) or other.endswith("/" + normalized):
                return True
        elif base == other.split("/")[-1]:
            return True
    return False


def _related_evidence(related_hits: list[dict]) -> list[dict]:
    evidence = []
    for hit in related_hits:
        meta = hit["metadata"]
        evidence.append({
            "role": "related",
            "relation": hit.get("relation"),
            "depth": hit.get("depth"),
            "origin": hit.get("origin"),
            "file_path": meta.get("file_path"),
            "symbol_name": meta.get("symbol_name"),
            "symbol_path": meta.get("symbol_path"),
            "start_line": meta.get("start_line"),
            "end_line": meta.get("end_line"),
            "snippet": snippet(hit.get("code") or ""),
            "reasons": [
                f"Included as a {hit.get('relation') or 'relative'} of {hit.get('origin')} at depth {hit.get('depth')}."
            ],
        })
    return evidence


def _apply_budget(fields: dict, max_chunks: int, max_tokens: int) -> None:
    """Drop the lowest-priority related snippets until the report fits the budget."""
    direct = fields.get("direct_evidence") or []
    related = fields.get("related_evidence") or []
    selected = list(direct[:max_chunks])
    used = _estimate(selected)
    kept_related = []
    for item in related:
        cost = max(1, len(item.get("snippet") or "") // 4)
        if len(selected) + len(kept_related) >= max_chunks:
            break
        if kept_related and used + cost > max_tokens:
            break
        kept_related.append(item)
        used += cost
    fields["direct_evidence"] = selected
    fields["related_evidence"] = kept_related
    fields["context_tokens_estimate"] = used
    omitted = len(related) - len(kept_related)
    if omitted > 0:
        fields.setdefault("assumptions", []).append(
            f"Omitted {omitted} related chunk(s) to stay within the context budget ({max_chunks} chunks / {max_tokens} tokens)."
        )


def _estimate(items: list[dict]) -> int:
    return sum(max(1, len(item.get("snippet") or "") // 4) for item in items)
