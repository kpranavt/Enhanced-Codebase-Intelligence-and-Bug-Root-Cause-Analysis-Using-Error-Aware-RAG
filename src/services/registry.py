"""Persistent registry of repositories the user has added."""

from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from src.services.paths import data_dir

_LOCK = threading.Lock()


def _path() -> Path:
    return data_dir() / "repositories.json"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load() -> dict:
    path = _path()
    if not path.exists():
        return {"repositories": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {"repositories": []}
    if not isinstance(data, dict) or not isinstance(data.get("repositories"), list):
        return {"repositories": []}
    return data


def _save(data: dict) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(path)


def recover_interrupted_jobs() -> None:
    """A process restart cannot resume an in-memory indexing thread."""
    with _LOCK:
        data = _load()
        changed = False
        for repo in data["repositories"]:
            if repo.get("status") == "indexing":
                repo["status"] = "failed"
                repo["error"] = "Indexing stopped because the server restarted."
                repo["job_id"] = None
                changed = True
        if changed:
            _save(data)


def list_repositories() -> list[dict]:
    with _LOCK:
        return [_public(repo) for repo in _load()["repositories"]]


def get_repository(repo_id: str) -> dict | None:
    with _LOCK:
        for repo in _load()["repositories"]:
            if repo["id"] == repo_id:
                return dict(repo)
    return None


def public_repository(repo_id: str) -> dict | None:
    repo = get_repository(repo_id)
    return _public(repo) if repo else None


def find_by_root(repo_root: str) -> dict | None:
    target = str(Path(repo_root).resolve())
    with _LOCK:
        for repo in _load()["repositories"]:
            if str(Path(repo.get("repo_root", "")).resolve()) == target:
                return dict(repo)
    return None


def create_repository(
    *,
    name: str,
    source_type: str,
    source_label: str,
    repo_root: str,
    owned: bool,
    persist_dir: str | None = None,
    upload_root: str | None = None,
) -> dict:
    repo_id = uuid.uuid4().hex[:12]
    record = {
        "id": repo_id,
        "name": name,
        "source_type": source_type,
        "source_label": source_label,
        "repo_root": str(Path(repo_root).resolve()),
        "persist_dir": str(Path(persist_dir).resolve()) if persist_dir else str((data_dir() / "indexes" / repo_id).resolve()),
        "upload_root": str(Path(upload_root).resolve()) if upload_root else None,
        "owned": owned,
        "status": "idle",
        "job_id": None,
        "file_count": 0,
        "chunk_count": 0,
        "function_count": 0,
        "class_count": 0,
        "languages": [],
        "last_indexed_at": None,
        "created_at": _now(),
        "error": None,
    }
    with _LOCK:
        data = _load()
        data["repositories"].insert(0, record)
        _save(data)
    return record


def update_repository(repo_id: str, **fields) -> dict | None:
    with _LOCK:
        data = _load()
        for repo in data["repositories"]:
            if repo["id"] == repo_id:
                repo.update(fields)
                _save(data)
                return dict(repo)
    return None


def delete_repository(repo_id: str) -> dict | None:
    with _LOCK:
        data = _load()
        kept = []
        removed = None
        for repo in data["repositories"]:
            if repo["id"] == repo_id:
                removed = dict(repo)
            else:
                kept.append(repo)
        if removed is None:
            return None
        data["repositories"] = kept
        _save(data)
        return removed


def _public(repo: dict) -> dict:
    return {
        "id": repo["id"],
        "name": repo["name"],
        "source_type": repo["source_type"],
        "location": repo.get("source_label") or "",
        "status": repo.get("status") or "idle",
        "job_id": repo.get("job_id"),
        "file_count": repo.get("file_count") or 0,
        "chunk_count": repo.get("chunk_count") or 0,
        "function_count": repo.get("function_count") or 0,
        "class_count": repo.get("class_count") or 0,
        "languages": repo.get("languages") or [],
        "last_indexed_at": repo.get("last_indexed_at"),
        "created_at": repo.get("created_at"),
        "error": repo.get("error"),
        "owned": bool(repo.get("owned")),
    }
