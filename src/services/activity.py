"""Append-only activity log backed by real operations. Nothing is seeded."""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone

from src.services.paths import data_dir

_LOCK = threading.Lock()
_MAX = 40


def _path():
    return data_dir() / "activity.json"


def record(kind: str, message: str, **extra) -> None:
    entry = {
        "kind": kind,
        "message": message,
        "at": datetime.now(timezone.utc).isoformat(),
        **extra,
    }
    path = _path()
    with _LOCK:
        items = []
        if path.exists():
            try:
                items = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                items = []
        if not isinstance(items, list):
            items = []
        items.insert(0, entry)
        path.write_text(json.dumps(items[:_MAX], indent=2), encoding="utf-8")


def recent(limit: int = 12) -> list[dict]:
    path = _path()
    if not path.exists():
        return []
    try:
        items = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    if not isinstance(items, list):
        return []
    return items[:limit]


def clear() -> int:
    path = _path()
    with _LOCK:
        count = len(recent(_MAX))
        if path.exists():
            path.write_text("[]", encoding="utf-8")
    return count
