"""Data passed between the bug-analysis stages."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class BugInput:
    title: str = ""
    description: str = ""
    error_message: str = ""
    exception_type: str = ""
    stack_trace: str = ""
    expected_behavior: str = ""
    actual_behavior: str = ""
    additional_context: str = ""


@dataclass
class StackFrame:
    file_path: str
    line: int | None
    function: str | None
    raw: str
    is_raise_site: bool = False


@dataclass
class ParsedBug:
    exception_type: str | None
    error_message: str | None
    frames: list[StackFrame] = field(default_factory=list)
    functions: list[str] = field(default_factory=list)
    classes: list[str] = field(default_factory=list)
    files: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    modules: list[str] = field(default_factory=list)
    stack_truncated: bool = False
    stack_frame_count: int = 0
