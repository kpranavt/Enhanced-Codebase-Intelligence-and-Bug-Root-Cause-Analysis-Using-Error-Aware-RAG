"""Counts derived from real parsed chunks."""

from __future__ import annotations

from src.parsing.chunker import CodeChunk


def chunk_kind(chunk: CodeChunk) -> str:
    node_type = chunk.node_type or ""
    if node_type == "module_preamble":
        return "preamble"
    if "class" in node_type or "interface" in node_type or node_type == "type_declaration":
        return "class"
    if any(token in node_type for token in ("function", "method", "constructor")):
        return "function"
    if node_type == "decorated_definition":
        for line in chunk.code.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("@"):
                continue
            if stripped.startswith("class "):
                return "class"
            return "function"
    return "other"


def summarize_chunks(chunks: list[CodeChunk]) -> dict:
    files: set[str] = set()
    languages: set[str] = set()
    functions = 0
    classes = 0
    for chunk in chunks:
        files.add(chunk.file_path)
        if chunk.language:
            languages.add(chunk.language)
        kind = chunk_kind(chunk)
        if kind == "function":
            functions += 1
        elif kind == "class":
            classes += 1
    return {
        "file_count": len(files),
        "chunk_count": len(chunks),
        "function_count": functions,
        "class_count": classes,
        "languages": sorted(languages),
    }
