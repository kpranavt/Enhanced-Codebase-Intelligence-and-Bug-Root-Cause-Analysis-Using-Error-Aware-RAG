"""File, symbol, and call-graph views over an indexed chunk cache."""

from __future__ import annotations

from src.parsing.chunker import CodeChunk
from src.services.stats import chunk_kind


def file_index(chunks: list[CodeChunk], query: str = "") -> list[dict]:
    needle = query.strip().lower()
    grouped: dict[str, dict] = {}
    for chunk in chunks:
        row = grouped.setdefault(chunk.file_path, {
            "path": chunk.file_path,
            "language": chunk.language,
            "functions": 0,
            "classes": 0,
            "chunks": 0,
        })
        row["chunks"] += 1
        kind = chunk_kind(chunk)
        if kind == "function":
            row["functions"] += 1
        elif kind == "class":
            row["classes"] += 1
    files = list(grouped.values())
    if needle:
        files = [row for row in files if needle in row["path"].lower()]
    return sorted(files, key=lambda row: row["path"])


def symbol_index(chunks: list[CodeChunk], query: str = "") -> list[dict]:
    needle = query.strip().lower()
    rows = []
    for chunk in chunks:
        if chunk.node_type == "module_preamble":
            continue
        if needle and needle not in chunk.symbol_path.lower() and needle not in chunk.file_path.lower():
            continue
        rows.append({
            "symbol_name": chunk.symbol_name,
            "symbol_path": chunk.symbol_path,
            "node_type": chunk.node_type,
            "kind": chunk_kind(chunk),
            "file_path": chunk.file_path,
            "start_line": chunk.start_line,
            "end_line": chunk.end_line,
            "calls": chunk.calls,
            "called_by": chunk.called_by,
            "docstring": chunk.docstring,
        })
    return rows


def dependencies_for(chunks: list[CodeChunk], symbol: str) -> dict:
    needle = symbol.strip().lower()
    matches = []
    for chunk in chunks:
        if chunk.node_type == "module_preamble":
            continue
        if needle and needle not in chunk.symbol_name.lower() and needle not in chunk.symbol_path.lower():
            continue
        matches.append({
            "symbol_path": chunk.symbol_path,
            "symbol_name": chunk.symbol_name,
            "file_path": chunk.file_path,
            "start_line": chunk.start_line,
            "end_line": chunk.end_line,
            "calls": chunk.calls,
            "called_by": chunk.called_by,
        })
    return {"query": symbol, "matches": matches[:50]}


def architecture_graph(chunks: list[CodeChunk], limit: int = 250) -> dict:
    files = {}
    symbols = []
    for chunk in chunks:
        files.setdefault(chunk.file_path, chunk.language)
        if chunk.node_type == "module_preamble":
            continue
        symbols.append(chunk)

    linked = [chunk for chunk in symbols if chunk.calls or chunk.called_by]
    unlinked = [chunk for chunk in symbols if chunk not in linked]
    chosen = linked + unlinked
    truncated = len(chosen) > limit
    chosen = chosen[:limit]
    keep = {chunk.symbol_path for chunk in chosen}

    nodes = []
    edges = []
    for path, language in sorted(files.items()):
        if not any(chunk.file_path == path for chunk in chosen):
            continue
        nodes.append({"id": f"file:{path}", "label": path, "kind": "file", "language": language, "file_path": path})
    symbol_to_file = {chunk.symbol_path: chunk.file_path for chunk in chosen}
    for chunk in chosen:
        nodes.append({
            "id": f"sym:{chunk.symbol_path}",
            "label": chunk.symbol_name,
            "kind": chunk_kind(chunk),
            "file_path": chunk.file_path,
            "symbol_path": chunk.symbol_path,
            "start_line": chunk.start_line,
            "end_line": chunk.end_line,
        })
        edges.append({
            "from": f"file:{chunk.file_path}",
            "to": f"sym:{chunk.symbol_path}",
            "kind": "contains",
        })
        for callee in chunk.calls:
            if callee in keep and callee != chunk.symbol_path:
                edges.append({
                    "from": f"sym:{chunk.symbol_path}",
                    "to": f"sym:{callee}",
                    "kind": "calls",
                })
                callee_file = symbol_to_file.get(callee)
                if callee_file and callee_file != chunk.file_path:
                    edges.append({
                        "from": f"file:{chunk.file_path}",
                        "to": f"file:{callee_file}",
                        "kind": "depends_on",
                    })
    deduped = _dedupe_edges(edges)
    return {
        "nodes": nodes,
        "edges": deduped,
        "truncated": truncated,
        "symbol_count": len(symbols),
        "shown_symbols": len(chosen),
        "file_count": sum(1 for n in nodes if n["kind"] == "file"),
        "edge_count": len(deduped),
    }


def _dedupe_edges(edges: list[dict]) -> list[dict]:
    seen = set()
    result = []
    for edge in edges:
        key = (edge["from"], edge["to"], edge["kind"])
        if key in seen:
            continue
        seen.add(key)
        result.append(edge)
    return result
