"""Background indexing jobs shared by the legacy and repository APIs."""

from __future__ import annotations

import logging
import shutil
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.indexing.pipeline import IndexCancelled, build_index
from src.services.activity import record
from src.services.registry import get_repository, update_repository
from src.services.stats import summarize_chunks

logger = logging.getLogger(__name__)

_LOCK = threading.Lock()
_JOBS: dict[str, dict[str, Any]] = {}


def get_job(job_id: str) -> dict | None:
    with _LOCK:
        job = _JOBS.get(job_id)
        return dict(job) if job else None


def request_cancel(job_id: str) -> dict:
    with _LOCK:
        job = _JOBS.get(job_id)
        if not job:
            raise KeyError(job_id)
        if job["status"] != "running":
            raise RuntimeError("Only a running indexing job can be cancelled")
        job["cancel"].set()
        job["stage"] = "cancelling"
        return dict(job)


def start_job(repo_id: str) -> str:
    repo = get_repository(repo_id)
    if repo is None:
        raise KeyError(repo_id)
    job_id = uuid.uuid4().hex[:12]
    with _LOCK:
        _JOBS[job_id] = {
            "job_id": job_id,
            "repo_id": repo_id,
            "status": "running",
            "file_count": 0,
            "chunk_count": 0,
            "error": None,
            "stage": "starting",
            "cancel": threading.Event(),
        }
    update_repository(repo_id, status="indexing", job_id=job_id, error=None)
    thread = threading.Thread(target=_run, args=(job_id, repo_id), daemon=True)
    thread.start()
    return job_id


def _run(job_id: str, repo_id: str) -> None:
    repo = get_repository(repo_id)
    if repo is None:
        _finish(job_id, "failed", error="Repository disappeared before indexing started")
        return

    def should_cancel() -> bool:
        with _LOCK:
            job = _JOBS.get(job_id)
            return bool(job and job["cancel"].is_set())

    def on_progress(file_count: int, chunk_count: int, stage: str) -> None:
        with _LOCK:
            job = _JOBS.get(job_id)
            if not job:
                return
            job["file_count"] = file_count
            job["chunk_count"] = chunk_count
            job["stage"] = stage

    try:
        _store, chunks = build_index(
            Path(repo["repo_root"]),
            repo["name"],
            repo["persist_dir"],
            on_progress=on_progress,
            should_cancel=should_cancel,
        )
        summary = summarize_chunks(chunks)
        update_repository(
            repo_id,
            status="ready",
            job_id=None,
            error=None,
            last_indexed_at=datetime.now(timezone.utc).isoformat(),
            **summary,
        )
        _finish(job_id, "completed", file_count=summary["file_count"], chunk_count=summary["chunk_count"])
        record(
            "index",
            f"Indexed {repo['name']}: {summary['file_count']} files, {summary['function_count']} functions.",
            repo_id=repo_id,
        )
    except IndexCancelled:
        update_repository(
            repo_id,
            status="cancelled",
            job_id=None,
            error="Indexing was cancelled. Re-index before relying on this repository.",
        )
        _finish(job_id, "cancelled", error="Indexing was cancelled")
        record("index", f"Indexing cancelled for {repo['name']}.", repo_id=repo_id)
    except Exception as exc:
        logger.exception("Indexing failed for %s", repo_id)
        update_repository(repo_id, status="failed", job_id=None, error=str(exc))
        _finish(job_id, "failed", error=str(exc))
        record("index", f"Indexing failed for {repo['name']}: {exc}", repo_id=repo_id)


def _finish(job_id: str, status: str, error: str | None = None, file_count: int | None = None, chunk_count: int | None = None) -> None:
    with _LOCK:
        job = _JOBS.get(job_id)
        if not job:
            return
        job["status"] = status
        job["stage"] = status
        job["error"] = error
        if file_count is not None:
            job["file_count"] = file_count
        if chunk_count is not None:
            job["chunk_count"] = chunk_count


def remove_owned_files(repo: dict) -> None:
    """Delete an index, and delete source files only when this app created them."""
    persist = Path(repo["persist_dir"])
    if persist.exists():
        shutil.rmtree(persist, ignore_errors=True)
    if not repo.get("owned"):
        return
    target = Path(repo["upload_root"]) if repo.get("upload_root") else Path(repo["repo_root"])
    if target.exists() and target.is_dir():
        shutil.rmtree(target, ignore_errors=True)
