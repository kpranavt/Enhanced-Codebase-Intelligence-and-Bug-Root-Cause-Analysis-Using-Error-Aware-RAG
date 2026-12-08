"""
Ingestion: clone (or reuse a local) repository and enumerate source files
that have a registered language config.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from src.parsing.language_registry import get_language_for_file

DEFAULT_IGNORE_DIRS = {
    ".git", "node_modules", "__pycache__", ".venv", "venv",
    "dist", "build", ".mypy_cache", ".pytest_cache", "vendor",
    "target", ".next", "coverage", "bower_components", "third_party",
    "third-party", "site-packages", ".tox", ".idea", ".vscode",
}

# Bundled or minified third-party code adds noise to retrieval and the graph.
MINIFIED_SUFFIXES = (".min.js", ".min.mjs", ".bundle.js", ".chunk.js", "-min.js")
MAX_SOURCE_BYTES = 1_000_000
MINIFIED_LINE_CHARS = 1000


def is_generated_or_vendored(path: Path) -> bool:
    """True for minified bundles and other files that are not hand-written source."""
    name = path.name.lower()
    if name.endswith(MINIFIED_SUFFIXES):
        return True
    try:
        size = path.stat().st_size
    except OSError:
        return True
    if size > MAX_SOURCE_BYTES:
        return True
    if size < 2048:
        return False
    try:
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            head = handle.read(65536)
    except OSError:
        return True
    lines = head.splitlines() or [head]
    longest = max(len(line) for line in lines)
    average = len(head) / max(1, len(lines))
    return longest > MINIFIED_LINE_CHARS * 5 or average > MINIFIED_LINE_CHARS / 4


@dataclass
class SourceFile:
    repo: str
    file_path: str        # path relative to repo root, used in metadata/citations
    absolute_path: Path
    language: str


def clone_repo(git_url: str, dest_dir: Path) -> Path:
    """Shallow-clone a GitHub repo into dest_dir. Returns the local repo path."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    repo_name = git_url.rstrip("/").split("/")[-1].removesuffix(".git")
    repo_path = dest_dir / repo_name
    if not repo_path.exists():
        # Never prompt for credentials, never follow file:// or other local transports,
        # and give up on slow or hanging remotes.
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "echo", "GIT_ALLOW_PROTOCOL": "https"}
        subprocess.run(
            ["git", "clone", "--depth", "1", "--single-branch", "--no-tags", "--", git_url, str(repo_path)],
            check=True,
            env=env,
            timeout=300,
            capture_output=True,
        )
    return repo_path


def iter_source_files(repo_root: Path, repo_name: str) -> list[SourceFile]:
    """Walk a local repo path and return every file with a supported language."""
    results: list[SourceFile] = []
    for path in repo_root.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(repo_root)
        # Check only folders inside the repo, not where the repo itself lives.
        if any(part in DEFAULT_IGNORE_DIRS for part in rel.parts[:-1]):
            continue
        language = get_language_for_file(path.name)
        if language is None:
            continue
        if is_generated_or_vendored(path):
            continue
        rel_path = rel.as_posix()
        results.append(SourceFile(
            repo=repo_name,
            file_path=rel_path,
            absolute_path=path,
            language=language,
        ))
    return results


def get_current_commit_sha(repo_root: Path) -> str:
    try:
        out = subprocess.run(
            ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
            check=True, capture_output=True, text=True,
        )
        return out.stdout.strip()
    except Exception:
        return "unknown"
