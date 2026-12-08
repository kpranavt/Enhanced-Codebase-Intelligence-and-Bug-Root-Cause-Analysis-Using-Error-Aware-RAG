"""JSON histories for chat and bug analysis."""

from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone

from src.services.paths import data_dir

_LOCK = threading.Lock()


def _read(name: str) -> list:
    path = data_dir() / name
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    return data if isinstance(data, list) else []


def _write(name: str, items: list) -> None:
    path = data_dir() / name
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, indent=2), encoding="utf-8")
    tmp.replace(path)


def append_chat(entry: dict, limit: int = 100) -> dict:
    entry = {"id": uuid.uuid4().hex[:12], "at": datetime.now(timezone.utc).isoformat(), **entry}
    with _LOCK:
        items = _read("chat_history.json")
        items.insert(0, entry)
        _write("chat_history.json", items[:limit])
    return entry


def list_chat(repo_id: str | None = None) -> list[dict]:
    items = _read("chat_history.json")
    if repo_id:
        items = [item for item in items if item.get("repo_id") == repo_id]
    return items


def clear_chat(repo_id: str | None = None) -> int:
    with _LOCK:
        items = _read("chat_history.json")
        if repo_id:
            kept = [item for item in items if item.get("repo_id") != repo_id]
        else:
            kept = []
        removed = len(items) - len(kept)
        _write("chat_history.json", kept)
        return removed


def save_bug(report: dict, limit: int = 50) -> dict:
    with _LOCK:
        items = _read("bug_history.json")
        items = [item for item in items if item.get("id") != report.get("id")]
        items.insert(0, report)
        _write("bug_history.json", items[:limit])
    return report


def list_bugs(repo_id: str | None = None) -> list[dict]:
    items = _read("bug_history.json")
    if repo_id:
        items = [item for item in items if item.get("repo_id") == repo_id]
    # History list omits large snippets; the detail endpoint returns the full report.
    brief = []
    for item in items:
        brief.append({
            "id": item.get("id"),
            "repo_id": item.get("repo_id"),
            "title": item.get("title") or item.get("bug_summary"),
            "bug_summary": item.get("bug_summary"),
            "most_likely_file": item.get("most_likely_file"),
            "most_likely_symbol": item.get("most_likely_symbol"),
            "confidence": item.get("confidence"),
            "confidence_label": item.get("confidence_label"),
            "ai_explanation": item.get("ai_explanation", item.get("llm_used")),
            "at": item.get("created_at"),
        })
    return brief


def get_bug(bug_id: str) -> dict | None:
    for item in _read("bug_history.json"):
        if item.get("id") == bug_id:
            return item
    return None


def clear_all() -> dict:
    """Remove every saved chat message and bug report (repositories are kept)."""
    with _LOCK:
        chats = len(_read("chat_history.json"))
        bugs = len(_read("bug_history.json"))
        _write("chat_history.json", [])
        _write("bug_history.json", [])
    return {"chat_messages": chats, "bug_reports": bugs}
