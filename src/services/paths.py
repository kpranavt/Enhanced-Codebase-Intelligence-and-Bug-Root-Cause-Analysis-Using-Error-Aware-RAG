"""Filesystem boundaries for repository registration and file reads."""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def data_dir() -> Path:
    raw = os.getenv("CODEBASE_RAG_DATA", "").strip()
    path = Path(raw) if raw else PROJECT_ROOT / "data"
    path.mkdir(parents=True, exist_ok=True)
    return path


def allowed_roots() -> list[Path]:
    roots = [
        PROJECT_ROOT,
        data_dir() / "uploads",
        PROJECT_ROOT / "_cloned_repos",
        Path.home() / "Desktop",
        Path.home() / "Documents",
        Path.home() / "Downloads",
        Path.home() / "OneDrive" / "Desktop",
        Path.home() / "OneDrive" / "Documents",
    ]
    extra = os.getenv("REPO_ALLOW_ROOTS", "")
    for piece in extra.split(os.pathsep):
        piece = piece.strip()
        if piece:
            roots.append(Path(piece))
    existing = []
    for root in roots:
        try:
            if root.exists():
                existing.append(root.resolve())
        except OSError:
            continue
    return existing


def is_within(path: Path, root: Path) -> bool:
    try:
        candidate = os.path.normcase(str(path.resolve()))
        base = os.path.normcase(str(root.resolve()))
    except OSError:
        return False
    return candidate == base or candidate.startswith(base + os.sep)


def assert_allowed_directory(raw_path: str) -> Path:
    """Resolve a user-supplied repository directory and reject paths outside the allow list."""
    if raw_path is None or not str(raw_path).strip():
        raise ValueError("A repository path is required")
    text = str(raw_path).strip()
    if "\x00" in text:
        raise ValueError("Invalid repository path")
    path = Path(text)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    try:
        resolved = path.resolve()
    except OSError as exc:
        raise ValueError(f"Cannot read repository path: {exc}") from exc
    if not resolved.exists() or not resolved.is_dir():
        raise ValueError(f"Repository directory does not exist: {resolved}")
    if not any(is_within(resolved, root) for root in allowed_roots()):
        readable = ", ".join(str(root) for root in allowed_roots())
        raise ValueError(
            "That directory is outside the allowed roots. "
            f"Choose a folder inside the project, Desktop, Documents, Downloads, or REPO_ALLOW_ROOTS. "
            f"Currently allowed: {readable}"
        )
    return resolved


def safe_child(root: Path, relative: str) -> Path:
    """Resolve a relative file path and reject traversal outside root."""
    if relative is None or not str(relative).strip():
        raise ValueError("A file path is required")
    rel = Path(str(relative).replace("\\", "/"))
    if rel.is_absolute() or any(part == ".." for part in rel.parts):
        raise ValueError("File path must stay inside the repository")
    root_resolved = root.resolve()
    candidate = (root_resolved / rel).resolve()
    if not is_within(candidate, root_resolved):
        raise ValueError("File path must stay inside the repository")
    return candidate
