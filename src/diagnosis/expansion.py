"""Pull a limited set of callers and callees around the top-ranked functions.

Uses the call lists already stored on chunks by the existing call-graph pass.
"""

from __future__ import annotations

from src.parsing.chunker import CodeChunk


def _csv(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item) for item in value if item]
    return [part for part in str(value).split(",") if part]


def expand_related(
    seeds: list,
    chunks: list[CodeChunk],
    *,
    depth: int,
    max_functions: int,
) -> list[dict]:
    """
    Return related chunks not already in `seeds`.

    `seeds` are RankedLocation-like objects with chunk_id and symbol_path.
    Depth 1 means callers and callees of the seeds only.
    """
    if depth <= 0 or max_functions <= 0:
        return []

    by_symbol: dict[str, list[CodeChunk]] = {}
    by_id: dict[str, CodeChunk] = {}
    for chunk in chunks:
        by_id[chunk.chunk_id] = chunk
        by_symbol.setdefault(chunk.symbol_path, []).append(chunk)

    seed_ids = {seed.chunk_id for seed in seeds}
    seen_symbols = {seed.symbol_path for seed in seeds}
    frontier = [(seed.symbol_path, 0, seed.symbol_path) for seed in seeds]
    related: list[dict] = []
    counted: set[str] = set()

    while frontier and len(counted) < max_functions:
        symbol_path, current_depth, origin = frontier.pop(0)
        if current_depth >= depth:
            continue
        for chunk in by_symbol.get(symbol_path, []):
            neighbors = _csv(chunk.calls) + _csv(chunk.called_by)
            for neighbor in neighbors:
                if neighbor in seen_symbols:
                    continue
                seen_symbols.add(neighbor)
                group = by_symbol.get(neighbor, [])
                if not group:
                    continue
                counted.add(neighbor)
                for target in group:
                    if target.chunk_id in seed_ids or target.node_type == "module_preamble":
                        continue
                    relation = "callee" if neighbor in _csv(chunk.calls) else "caller"
                    related.append({
                        "id": target.chunk_id,
                        "code": target.code,
                        "metadata": target.to_metadata(),
                        "via_dependency": True,
                        "relation": relation,
                        "depth": current_depth + 1,
                        "origin": origin,
                    })
                frontier.append((neighbor, current_depth + 1, origin))
                if len(counted) >= max_functions:
                    break
            if len(counted) >= max_functions:
                break

    # Include parent class constructor / surrounding class context for method seeds when budget remains.
    if len(counted) < max_functions:
        for seed in seeds:
            seed_chunk = by_id.get(seed.chunk_id)
            if not seed_chunk or not seed_chunk.parent_class:
                continue
            parent_init = f"{seed_chunk.parent_class}.__init__"
            for candidate_path in (parent_init, seed_chunk.parent_class):
                if len(counted) >= max_functions:
                    break
                if candidate_path in seen_symbols:
                    continue
                group = [
                    c for c in by_symbol.get(candidate_path, [])
                    if c.file_path == seed_chunk.file_path and c.chunk_id not in seed_ids
                ]
                if not group:
                    continue
                seen_symbols.add(candidate_path)
                counted.add(candidate_path)
                for target in group:
                    related.append({
                        "id": target.chunk_id,
                        "code": target.code,
                        "metadata": target.to_metadata(),
                        "via_dependency": True,
                        "relation": "parent_context",
                        "depth": 1,
                        "origin": seed.symbol_path,
                    })

    return _dedupe(related)


def _dedupe(items: list[dict]) -> list[dict]:
    seen = set()
    result = []
    for item in items:
        if item["id"] in seen:
            continue
        seen.add(item["id"])
        result.append(item)
    return result
