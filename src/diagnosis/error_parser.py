"""Extract files, symbols, and exception facts from a bug report.

The parser is deliberately rule-based. It does not guess a root cause.
"""

from __future__ import annotations

import re

from src.diagnosis.models import BugInput, ParsedBug, StackFrame

PY_FRAME = re.compile(
    r"""File ["'](?P<file>[^"']+)["'], line (?P<line>\d+), in (?P<func>[^\n]+)"""
)
JS_FRAME = re.compile(
    r"""at\s+(?:(?P<func>[\w$.<>]+)\s+\()?(?P<file>[^()\n]+?):(?P<line>\d+)(?::\d+)?\)?"""
)
JAVA_FRAME = re.compile(
    r"""at\s+(?P<qual>[\w.$]+)\((?P<file>[A-Za-z0-9_./\\-]+\.\w+):(?P<line>\d+)\)"""
)
GO_FRAME = re.compile(
    r"""^(?P<func>[A-Za-z0-9_./*()-]+)\([^\n]*\)\s*\n\s*(?P<file>[^\s:]+\.go):(?P<line>\d+)""",
    re.MULTILINE,
)
EXC_LINE = re.compile(
    r"(?P<type>[A-Za-z_][\w.]*(?:Error|Exception))\s*:\s*(?P<msg>[^\n]*)"
)
PANIC_LINE = re.compile(r"^\s*panic:\s*(?P<msg>[^\n]+)", re.MULTILINE)
PATH_RE = re.compile(
    r"(?:[\w.-]+[\\/])+[\w.-]+\.(?:py|js|jsx|ts|tsx|go|java)|[\w.-]+\.(?:py|js|jsx|ts|tsx|go|java)"
)
BACKTICK_IDENT = re.compile(r"`([A-Za-z_][A-Za-z0-9_.]*)`")
# Identifiers written in prose: snake_case needs an underscore and lowerCamelCase
# needs an inner capital, so ordinary English words are not taken as code names.
SNAKE = re.compile(r"\b[a-z][a-z0-9]*_[a-z0-9_]+\b|\b_[a-z][a-z0-9_]+\b")
LOWER_CAMEL = re.compile(r"\b[a-z][a-z0-9]+[A-Z][A-Za-z0-9]*\b")
CAMEL = re.compile(r"\b[A-Z][a-z0-9]+[A-Z][A-Za-z0-9]*\b")

EXTERNAL_PATH_MARKERS = (
    "/site-packages/",
    "/dist-packages/",
    "/node_modules/",
    "/lib/python",
    "<frozen ",
)

STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "into", "when", "where",
    "what", "which", "while", "have", "has", "had", "not", "but", "are", "was",
    "were", "been", "being", "does", "did", "can", "could", "should", "would",
    "about", "after", "before", "because", "there", "their", "them", "then",
    "than", "just", "only", "also", "error", "errors", "exception", "exceptions",
    "traceback", "file", "line", "code", "bug", "issue", "fails", "failed",
    "failure", "using", "use", "used", "via", "none", "null", "true", "false",
    "self", "return", "raise", "object", "attribute", "most", "recent", "call",
    "last", "during", "handling", "above", "another",
}
IGNORED_FUNCTIONS = {"<module>", "<anonymous>", "anonymous", "unknown", "none", "module"}
MAX_FRAMES_KEPT = 24


def _is_external_frame(file_path: str) -> bool:
    lowered = file_path.replace("\\", "/").lower()
    return any(marker in lowered for marker in EXTERNAL_PATH_MARKERS)


def parse_bug(report: BugInput) -> ParsedBug:
    stack = report.stack_trace or ""
    all_frames = _parse_frames(stack)
    project_frames = [f for f in all_frames if not _is_external_frame(f.file_path)]
    frames = project_frames if project_frames else all_frames
    truncated = False
    total_frames = len(all_frames)
    if len(frames) > MAX_FRAMES_KEPT:
        # Keep the oldest frames and the frames closest to the raise site.
        head = MAX_FRAMES_KEPT // 2
        frames = frames[:head] + frames[-(MAX_FRAMES_KEPT - head):]
        truncated = True
    elif len(all_frames) > len(frames) and total_frames > MAX_FRAMES_KEPT:
        truncated = True

    exception_type = (report.exception_type or "").strip() or None
    error_message = (report.error_message or "").strip() or None
    if stack:
        matches = list(EXC_LINE.finditer(stack))
        if matches:
            last = matches[-1]
            exception_type = exception_type or last.group("type").split(".")[-1]
            if not error_message:
                error_message = last.group("msg").strip() or None
        elif not exception_type:
            panic = PANIC_LINE.search(stack)
            if panic:
                exception_type = "Panic"
                if not error_message:
                    error_message = panic.group("msg").strip() or None

    if not exception_type:
        prose = " ".join(filter(None, [report.title, report.description, report.actual_behavior, error_message]))
        found = EXC_LINE.search(prose) or re.search(r"\b([A-Za-z_][\w]*(?:Error|Exception))\b", prose)
        if found:
            exception_type = found.group(1).split(".")[-1]

    functions = _unique([frame.function.split(".")[-1] for frame in frames if frame.function])
    files = _unique([_normalize(frame.file_path) for frame in frames if frame.file_path])
    classes: list[str] = []

    prose = "\n".join(filter(None, [
        report.title, report.description, report.expected_behavior,
        report.actual_behavior, report.additional_context, error_message, exception_type,
    ]))
    for match in PATH_RE.findall(prose):
        files.append(_normalize(match))
    files = _unique(files)

    for ident in BACKTICK_IDENT.findall(prose):
        leaf = ident.split(".")[-1]
        if leaf[0].isupper() and not leaf.endswith(("Error", "Exception")):
            classes.append(leaf)
        elif leaf.lower() not in STOPWORDS and leaf.lower() not in IGNORED_FUNCTIONS:
            functions.append(leaf)
        if "." in ident:
            head = ident.split(".")[0]
            if head and head[0].isupper() and not head.endswith(("Error", "Exception")):
                classes.append(head)

    for token in SNAKE.findall(prose) + LOWER_CAMEL.findall(prose):
        if token.lower() not in STOPWORDS and token.lower() not in IGNORED_FUNCTIONS:
            functions.append(token)
    functions = _unique(functions)[:20]

    for token in CAMEL.findall(prose):
        if token.endswith("Error") or token.endswith("Exception"):
            continue
        if exception_type and token == exception_type:
            continue
        classes.append(token)
    classes = _unique(classes)[:12]

    modules = _unique([
        part for path in files for part in path.replace("\\", "/").split("/")[:-1] if part and part not in {".", ".."}
    ])[:12]

    keywords = _keywords(" ".join(filter(None, [exception_type, error_message, report.title, report.actual_behavior])))
    return ParsedBug(
        exception_type=exception_type,
        error_message=error_message,
        frames=frames,
        functions=functions,
        classes=classes,
        files=files,
        keywords=keywords,
        modules=modules,
        stack_truncated=truncated,
        stack_frame_count=total_frames,
    )


def _parse_frames(stack: str) -> list[StackFrame]:
    frames: list[StackFrame] = []
    seen: set[tuple] = set()

    def add(file_path: str, line: int | None, function: str | None, raw: str, style: str) -> None:
        function = (function or "").strip()
        if function.lower() in IGNORED_FUNCTIONS:
            function = None
        file_path = _normalize(file_path.strip())
        key = (file_path, line, function)
        if key in seen:
            return
        seen.add(key)
        frames.append((style, StackFrame(file_path=file_path, line=line, function=function, raw=raw.strip())))

    for match in PY_FRAME.finditer(stack):
        add(match.group("file"), int(match.group("line")), match.group("func"), match.group(0), "py")
    for match in JAVA_FRAME.finditer(stack):
        qual = match.group("qual")
        parts = qual.split(".")
        function = parts[-1]
        add(match.group("file"), int(match.group("line")), function, match.group(0), "top_first")
    for match in JS_FRAME.finditer(stack):
        file_path = match.group("file").strip()
        if file_path.startswith("http") or " " in file_path:
            continue
        add(file_path, int(match.group("line")), match.group("func"), match.group(0), "top_first")
    for match in GO_FRAME.finditer(stack):
        func = match.group("func").split("/")[-1].split(".")[-1]
        add(match.group("file"), int(match.group("line")), func, match.group(0), "top_first")

    if frames:
        # Python tracebacks end at the raise site; JS/Java/Go tracebacks start at it.
        if frames[0][0] == "py":
            frames[-1][1].is_raise_site = True
        else:
            frames[0][1].is_raise_site = True
    return [frame for _, frame in frames]


def _keywords(text: str) -> list[str]:
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9]{2,}", text or "")
    kept: list[str] = []
    for token in tokens:
        pieces = re.findall(r"[A-Z]?[a-z0-9]+|[A-Z]+(?![a-z])", token) or [token]
        for piece in pieces:
            lower = piece.lower()
            if len(lower) < 3 or lower in STOPWORDS:
                continue
            kept.append(lower)
    return _unique(kept)[:15]


def _normalize(path: str) -> str:
    return path.replace("\\", "/").lstrip("./")


def _unique(items: list[str | None]) -> list[str]:
    seen = set()
    result = []
    for item in items:
        if not item:
            continue
        key = item.strip()
        marker = key.lower()
        if not key or marker in seen:
            continue
        seen.add(marker)
        result.append(key)
    return result
