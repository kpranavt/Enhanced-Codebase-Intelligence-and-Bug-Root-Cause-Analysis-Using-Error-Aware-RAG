"""Explainable weighted ranking of candidate code locations.

Each signal is scaled to 0–1. The score is the weighted sum. Weights are
normalized so they sum to 1, which keeps confidence on a stable scale.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from src.diagnosis.models import ParsedBug
from src.services.settings import normalize_weights


@dataclass
class RankedLocation:
    chunk_id: str
    file_path: str
    symbol_name: str
    symbol_path: str
    node_type: str
    start_line: int
    end_line: int
    code: str
    score: float
    signals: dict[str, float]
    contributions: dict[str, float]
    reasons: list[str] = field(default_factory=list)


def rank_locations(candidates: list[dict], parsed: ParsedBug, weights: dict | None = None) -> list[RankedLocation]:
    normalized = normalize_weights(weights)
    frame_functions = {frame.function.lower() for frame in parsed.frames if frame.function}
    raise_functions = {frame.function.lower() for frame in parsed.frames if frame.function and frame.is_raise_site}
    frame_files = [frame.file_path for frame in parsed.frames if frame.file_path]
    mentioned_files = list(parsed.files)
    function_names = {name.lower() for name in parsed.functions}
    class_names = {name.lower() for name in parsed.classes}
    keywords = [word.lower() for word in parsed.keywords]

    ranked: list[RankedLocation] = []
    for hit in candidates:
        meta = hit.get("metadata") or {}
        file_path = str(meta.get("file_path") or "").replace("\\", "/")
        symbol_name = str(meta.get("symbol_name") or "")
        symbol_path = str(meta.get("symbol_path") or symbol_name)
        parent_class = str(meta.get("parent_class") or "")
        node_type = str(meta.get("node_type") or "")
        start_line = int(meta.get("start_line") or 0)
        end_line = int(meta.get("end_line") or 0)
        code = hit.get("code") or ""
        docstring = meta.get("docstring") or ""
        line_hit, raise_line_hit = _frame_line_match(file_path, start_line, end_line, parsed.frames)
        signals = {
            "semantic": _semantic(hit),
            "keyword": _keyword(hit, keywords, symbol_name, code, docstring),
            "stack_trace": _stack(
                symbol_name, symbol_path, node_type, file_path,
                frame_functions, raise_functions, frame_files, line_hit, raise_line_hit,
            ),
            "symbol_match": _symbol_match(symbol_name, symbol_path, parent_class, function_names, class_names),
            "file_relevance": _file_relevance(file_path, mentioned_files, frame_files),
            "dependency": 1.0 if hit.get("via_dependency") else 0.0,
            "structural": _structural(node_type, docstring, line_hit, parsed),
        }
        contributions = {name: round(signals[name] * normalized[name], 4) for name in normalized}
        score = round(sum(contributions.values()), 4)
        reasons = _reasons(signals, symbol_name, file_path, parsed, line_hit)
        ranked.append(RankedLocation(
            chunk_id=str(hit.get("id") or ""),
            file_path=file_path,
            symbol_name=symbol_name,
            symbol_path=symbol_path,
            node_type=node_type,
            start_line=start_line,
            end_line=end_line,
            code=code,
            score=score,
            signals={name: round(value, 4) for name, value in signals.items()},
            contributions=contributions,
            reasons=reasons,
        ))

    ranked.sort(key=lambda item: (-item.score, -item.signals["stack_trace"], -item.signals["symbol_match"], item.file_path, item.start_line))
    return ranked


def _semantic(hit: dict) -> float:
    if "distance" in hit and hit["distance"] is not None:
        try:
            return _clamp(1.0 - float(hit["distance"]))
        except (TypeError, ValueError):
            return 0.0
    return 0.0


def _keyword(hit: dict, keywords: list[str], symbol_name: str, code: str, docstring: str) -> float:
    bm25 = hit.get("bm25_score")
    bm25_signal = 0.0
    if isinstance(bm25, (int, float)) and bm25 > 0:
        bm25_signal = _clamp(float(bm25) / (float(bm25) + 5.0))
    overlap = 0.0
    if keywords:
        haystack = f"{symbol_name}\n{docstring}\n{code[:800]}".lower()
        hits = sum(1 for word in keywords if word in haystack)
        overlap = hits / len(keywords)
    return _clamp(max(bm25_signal, overlap))


def _frame_line_match(file_path: str, start_line: int, end_line: int, frames: list) -> tuple[bool, bool]:
    if start_line <= 0 or end_line < start_line:
        return False, False
    any_hit = False
    raise_hit = False
    for frame in frames:
        if frame.line is None or not frame.file_path:
            continue
        if _matches_any_file(file_path, [frame.file_path]) and start_line <= frame.line <= end_line:
            any_hit = True
            if getattr(frame, "is_raise_site", False):
                raise_hit = True
    return any_hit, raise_hit


def _symbol_match(
    symbol_name: str,
    symbol_path: str,
    parent_class: str,
    function_names: set[str],
    class_names: set[str],
) -> float:
    name = symbol_name.lower()
    if name and name in function_names:
        return 1.0
    if name and name in class_names:
        return 0.9
    if parent_class and parent_class.lower() in class_names:
        return 0.55
    if symbol_path and any(symbol_path.lower().endswith("." + fn) for fn in function_names):
        return 1.0
    return 0.0


def _structural(node_type: str, docstring: str, line_hit: bool, parsed: ParsedBug) -> float:
    if node_type == "module_preamble":
        return 0.15
    if line_hit:
        return 1.0
    base = 0.65 if node_type else 0.45
    if "function" in node_type or "method" in node_type or "constructor" in node_type or node_type == "decorated_definition":
        base = 0.75
    elif "class" in node_type or "interface" in node_type:
        base = 0.65 if parsed.classes else 0.55
    if docstring:
        base = min(1.0, base + 0.1)
    return base


def _stack(
    symbol_name: str,
    symbol_path: str,
    node_type: str,
    file_path: str,
    functions: set[str],
    raise_functions: set[str],
    files: list[str],
    line_hit: bool,
    raise_line_hit: bool,
) -> float:
    name = symbol_name.lower()
    path = symbol_path.lower()
    if name and (name in raise_functions or any(path.endswith("." + func) or path == func for func in raise_functions)):
        return 1.0
    if raise_line_hit and node_type != "module_preamble":
        return 0.98
    if name and (name in functions or any(path.endswith("." + func) or path == func for func in functions)):
        return 0.85
    if line_hit and node_type != "module_preamble":
        return 0.82
    if files and _matches_any_file(file_path, files):
        return 0.15 if node_type == "module_preamble" else 0.45
    return 0.0


def _file_relevance(file_path: str, mentioned: list[str], frames: list[str]) -> float:
    if _matches_any_file(file_path, mentioned) or _matches_any_file(file_path, frames):
        return 1.0
    return 0.0


def _matches_any_file(file_path: str, candidates: list[str]) -> bool:
    normalized = file_path.replace("\\", "/").lower()
    base = normalized.split("/")[-1]
    for candidate in candidates:
        other = candidate.replace("\\", "/").lower().lstrip("./")
        if not other:
            continue
        other_base = other.split("/")[-1]
        if "/" in other or "\\" in candidate:
            if normalized == other or normalized.endswith("/" + other) or other.endswith("/" + normalized):
                return True
        elif base == other_base:
            return True
    return False


def _reasons(signals: dict[str, float], symbol_name: str, file_path: str, parsed: ParsedBug, line_hit: bool = False) -> list[str]:
    reasons = []
    if signals["stack_trace"] >= 1:
        reasons.append(f"A stack frame names {symbol_name}.")
    elif line_hit:
        reasons.append(f"A stack frame line number falls inside {symbol_name} in {file_path}.")
    elif signals["stack_trace"] > 0:
        reasons.append(f"A stack frame points at {file_path}, but not at this symbol.")
    if signals["symbol_match"] > 0:
        reasons.append(f"The symbol {symbol_name} matches an identifier from the bug report.")
    if signals["file_relevance"] > 0:
        reasons.append(f"{file_path} matches a file named in the report or stack trace.")
    if signals["keyword"] >= 0.34:
        reasons.append("The code overlaps error keywords from the report.")
    if signals["semantic"] >= 0.35:
        reasons.append("The chunk is semantically close to the enriched query.")
    if signals["dependency"] > 0:
        reasons.append("The chunk is a caller or callee of a higher-ranked function.")
    if signals.get("structural", 0) >= 0.9:
        reasons.append("Structural AST boundaries and line range match the fault site.")
    if not reasons:
        if parsed.exception_type:
            reasons.append("The chunk was returned for the enriched query, with no direct stack or symbol match.")
        else:
            reasons.append("The chunk matched the bug description without a stack trace or exact symbol.")
    return reasons


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, value))
