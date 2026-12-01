"""Turn a parsed bug report into a short retrieval query.

The full stack trace is intentionally left out. File and function names are
capped so one long traceback cannot drown the description.
"""

from __future__ import annotations

from src.diagnosis.models import BugInput, ParsedBug

MAX_QUERY_CHARS = 1200


def build_enriched_query(report: BugInput, parsed: ParsedBug) -> str:
    parts: list[str] = []
    if parsed.exception_type:
        parts.append(parsed.exception_type)
    if parsed.error_message:
        parts.append(_clip(parsed.error_message, 240))

    description = (report.description or report.title or "").strip()
    if description:
        sentence = description.split("\n", 1)[0]
        parts.append(_clip(sentence, 280))
    if report.actual_behavior:
        parts.append("actual: " + _clip(report.actual_behavior.strip(), 180))
    if report.expected_behavior:
        parts.append("expected: " + _clip(report.expected_behavior.strip(), 180))

    if parsed.functions:
        parts.append("functions: " + " ".join(parsed.functions[:8]))
    if parsed.classes:
        parts.append("classes: " + " ".join(parsed.classes[:6]))
    if parsed.files:
        names = []
        for path in parsed.files[:8]:
            segments = path.replace("\\", "/").split("/")
            names.append("/".join(segments[-2:]) if len(segments) > 1 else segments[-1])
        parts.append("files: " + " ".join(names))
    if parsed.modules:
        parts.append("modules: " + " ".join(parsed.modules[:6]))
    if parsed.keywords:
        parts.append("keywords: " + " ".join(parsed.keywords[:12]))

    query = "\n".join(part for part in parts if part).strip()
    if len(query) > MAX_QUERY_CHARS:
        query = query[: MAX_QUERY_CHARS - 1].rstrip() + "…"
    return query


def _clip(text: str, limit: int) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"
