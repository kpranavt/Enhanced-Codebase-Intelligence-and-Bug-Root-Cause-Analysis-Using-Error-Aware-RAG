"""HTTP routes for repository management, chat, bug analysis, and evaluation."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

from src.server.security import ID_RE
from src.services import activity, explore, history, indexing, registry
from src.services.paths import assert_allowed_directory, safe_child
from src.services.qa import answer_question
from src.services.retrieval_runtime import load_chunks
from src.services.settings import public_settings, update_settings
from src.services.sources import clone_github, extract_zip

logger = logging.getLogger(__name__)

MAX_VIEW_BYTES = 2 * 1024 * 1024

dashboard_router = APIRouter(prefix="/api", tags=["dashboard"])
repo_router = APIRouter(prefix="/api/repositories", tags=["repositories"])
chat_router = APIRouter(prefix="/api/chat", tags=["chat"])
bug_router = APIRouter(prefix="/api/bugs", tags=["bugs"])
evaluation_router = APIRouter(prefix="/api/evaluation", tags=["evaluation"])
settings_router = APIRouter(prefix="/api/settings", tags=["settings"])


class LocalRepoRequest(BaseModel):
    path: str = Field(min_length=1, max_length=500)
    name: str | None = Field(default=None, max_length=120)


class CloneRequest(BaseModel):
    url: str = Field(min_length=8, max_length=300)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    repo_id: str | None = Field(default=None, max_length=12)
    top_k: int | None = Field(default=None, ge=1, le=20)


class BugRequest(BaseModel):
    repo_id: str = Field(default="", max_length=12)
    title: str = Field(default="", max_length=200)
    description: str = Field(default="", max_length=20000)
    error_message: str = Field(default="", max_length=8000)
    exception_type: str = Field(default="", max_length=200)
    stack_trace: str = Field(default="", max_length=100000)
    expected_behavior: str = Field(default="", max_length=8000)
    actual_behavior: str = Field(default="", max_length=8000)
    additional_context: str = Field(default="", max_length=8000)


class SettingsPatch(BaseModel):
    top_k: int | None = Field(default=None, ge=1, le=20)
    expansion_depth: int | None = Field(default=None, ge=0, le=3)
    max_related_functions: int | None = Field(default=None, ge=0, le=20)
    max_context_chunks: int | None = Field(default=None, ge=1, le=30)
    max_context_tokens: int | None = Field(default=None, ge=500, le=20000)
    embedding_backend: str | None = Field(default=None, max_length=20)
    local_embedding_model: str | None = Field(default=None, max_length=120)
    ranking_weights: dict[str, float] | None = None


def _require_repo(repo_id: str) -> dict:
    if not ID_RE.match(repo_id or ""):
        raise HTTPException(status_code=404, detail="Repository not found")
    repo = registry.get_repository(repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail="Repository not found")
    return repo


def _require_index(repo: dict) -> list:
    if repo.get("status") != "ready":
        raise HTTPException(status_code=409, detail="Index this repository before using it")
    try:
        return load_chunks(Path(repo["persist_dir"]))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=409, detail="The index cache is missing. Re-index the repository.") from exc


def _public_job(job: dict | None) -> dict:
    if not job:
        raise HTTPException(status_code=404, detail="Indexing job not found")
    return {key: value for key, value in job.items() if key != "cancel"}


@dashboard_router.get("/health")
def health():
    return {"status": "ok"}


@dashboard_router.post("/demo/reset")
def reset_demo_data():
    """Clear chat history, bug history, and the activity log before a demo."""
    cleared = history.clear_all()
    cleared["activity_entries"] = activity.clear()
    return cleared


@dashboard_router.get("/dashboard")
def dashboard():
    repos = registry.list_repositories()
    ready = [repo for repo in repos if repo["status"] == "ready"]
    return {
        "repositories": repos,
        "totals": {
            "repositories": len(repos),
            "ready": len(ready),
            "files": sum(repo["file_count"] for repo in ready),
            "functions": sum(repo["function_count"] for repo in ready),
            "classes": sum(repo["class_count"] for repo in ready),
            "chunks": sum(repo["chunk_count"] for repo in ready),
        },
        "recent_activity": activity.recent(),
    }


@repo_router.get("")
def list_repos():
    return {"repositories": registry.list_repositories()}


@repo_router.post("")
def add_local_repo(body: LocalRepoRequest):
    try:
        root = assert_allowed_directory(body.path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    existing = registry.find_by_root(str(root))
    if existing:
        return registry.public_repository(existing["id"])
    record = registry.create_repository(
        name=(body.name or root.name).strip() or root.name,
        source_type="local",
        source_label=str(root),
        repo_root=str(root),
        owned=False,
    )
    activity.record("repository", f"Added local repository {record['name']}.", repo_id=record["id"])
    return registry.public_repository(record["id"])


@repo_router.post("/clone")
def clone_repo(body: CloneRequest):
    try:
        root = clone_github(body.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Clone failed")
        raise HTTPException(status_code=400, detail="Could not clone the repository. Check that the URL is a public repository and try again.") from exc
    existing = registry.find_by_root(str(root))
    if existing:
        return registry.public_repository(existing["id"])
    record = registry.create_repository(
        name=root.name,
        source_type="github",
        source_label=body.url.strip(),
        repo_root=str(root),
        owned=True,
    )
    activity.record("repository", f"Cloned {body.url.strip()}.", repo_id=record["id"])
    return registry.public_repository(record["id"])


@repo_router.post("/upload")
async def upload_repo(file: UploadFile = File(...)):
    payload = await file.read()
    try:
        root, container, name = extract_zip(payload, file.filename or "repository.zip")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Zip upload failed")
        raise HTTPException(status_code=400, detail="Could not read that zip archive") from exc
    record = registry.create_repository(
        name=name,
        source_type="upload",
        source_label=file.filename or "upload.zip",
        repo_root=str(root),
        owned=True,
        upload_root=str(container),
    )
    activity.record("repository", f"Uploaded {file.filename or name}.", repo_id=record["id"])
    return registry.public_repository(record["id"])


@repo_router.get("/{repo_id}")
def get_repo(repo_id: str):
    repo = registry.public_repository(repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail="Repository not found")
    return repo


@repo_router.delete("/{repo_id}")
def delete_repo(repo_id: str):
    repo = _require_repo(repo_id)
    if repo.get("status") == "indexing" and repo.get("job_id"):
        try:
            indexing.request_cancel(repo["job_id"])
        except (KeyError, RuntimeError):
            pass
    removed = registry.delete_repository(repo_id)
    if removed:
        indexing.remove_owned_files(removed)
        activity.record("repository", f"Deleted repository {removed['name']}.", repo_id=repo_id)
    return {"deleted": True, "id": repo_id}


@repo_router.post("/{repo_id}/index")
def index_repo(repo_id: str):
    repo = _require_repo(repo_id)
    if repo.get("status") == "indexing":
        raise HTTPException(status_code=409, detail="Indexing is already running for this repository")
    try:
        job_id = indexing.start_job(repo_id)
    except Exception as exc:
        logger.exception("Could not start indexing")
        raise HTTPException(status_code=500, detail="Could not start indexing. Check the server log for details.") from exc
    return {"job_id": job_id, "repo_id": repo_id}


@repo_router.post("/{repo_id}/index/cancel")
def cancel_index(repo_id: str):
    repo = _require_repo(repo_id)
    job_id = repo.get("job_id")
    if not job_id:
        raise HTTPException(status_code=409, detail="This repository is not indexing")
    try:
        job = indexing.request_cancel(job_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Indexing job not found") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _public_job(job)


@repo_router.get("/{repo_id}/index-status")
def index_status(repo_id: str):
    repo = _require_repo(repo_id)
    job_id = repo.get("job_id")
    if not job_id:
        return {
            "job_id": None,
            "repo_id": repo_id,
            "status": repo.get("status"),
            "file_count": repo.get("file_count") or 0,
            "chunk_count": repo.get("chunk_count") or 0,
            "error": repo.get("error"),
            "stage": repo.get("status"),
        }
    job = indexing.get_job(job_id)
    if job is None:
        public = registry.public_repository(repo_id)
        return {
            "job_id": job_id,
            "repo_id": repo_id,
            "status": public["status"] if public else "unknown",
            "file_count": public["file_count"] if public else 0,
            "chunk_count": public["chunk_count"] if public else 0,
            "error": public["error"] if public else None,
            "stage": public["status"] if public else "unknown",
        }
    return _public_job(job)


@repo_router.get("/{repo_id}/files")
def list_files(repo_id: str, q: str = Query(default="", max_length=200)):
    chunks = _require_index(_require_repo(repo_id))
    return {"files": explore.file_index(chunks, q)}


@repo_router.get("/{repo_id}/file")
def read_file(repo_id: str, path: str = Query(min_length=1, max_length=500)):
    repo = _require_repo(repo_id)
    chunks = _require_index(repo)
    try:
        target = safe_child(Path(repo["repo_root"]), path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    normalized = path.replace("\\", "/")
    known = {chunk.file_path.replace("\\", "/") for chunk in chunks}
    if normalized not in known:
        raise HTTPException(status_code=404, detail="That file is not in the index")
    if not target.is_file():
        raise HTTPException(status_code=404, detail="The indexed file is no longer on disk")
    if target.stat().st_size > MAX_VIEW_BYTES:
        raise HTTPException(status_code=413, detail="This file is too large to display (limit 2 MB).")
    content = target.read_text(encoding="utf-8", errors="replace")
    symbols = [row for row in explore.symbol_index(chunks) if row["file_path"].replace("\\", "/") == normalized]
    indexed_at = repo.get("last_indexed_at")
    stale = False
    if indexed_at:
        try:
            indexed_dt = datetime.fromisoformat(indexed_at)
            modified = datetime.fromtimestamp(target.stat().st_mtime, timezone.utc)
            stale = modified > indexed_dt
        except ValueError:
            stale = False
    return {
        "path": normalized,
        "content": content,
        "line_count": content.count("\n") + 1 if content else 0,
        "symbols": symbols,
        "stale": stale,
    }


@repo_router.get("/{repo_id}/symbols")
def list_symbols(repo_id: str, q: str = Query(default="", max_length=200)):
    chunks = _require_index(_require_repo(repo_id))
    return {"symbols": explore.symbol_index(chunks, q)}


@repo_router.get("/{repo_id}/dependencies")
def dependencies(repo_id: str, symbol: str = Query(default="", max_length=300)):
    chunks = _require_index(_require_repo(repo_id))
    return explore.dependencies_for(chunks, symbol)


@repo_router.get("/{repo_id}/architecture")
def architecture(repo_id: str):
    chunks = _require_index(_require_repo(repo_id))
    return explore.architecture_graph(chunks)


@repo_router.get("/{repo_id}/call-graph")
def call_graph(repo_id: str):
    graph = architecture(repo_id)
    return {
        "edges": [edge for edge in graph["edges"] if edge["kind"] == "calls"],
        "truncated": graph["truncated"],
    }


@chat_router.post("")
def chat(body: ChatRequest):
    repo_id = (body.repo_id or "").strip()
    if not repo_id:
        raise HTTPException(status_code=400, detail="Select an indexed repository before asking a question")
    repo = _require_repo(repo_id)
    _require_index(repo)
    try:
        result = answer_question(body.question, Path(repo["persist_dir"]), top_k=body.top_k)
    except Exception as exc:
        logger.exception("Chat failed")
        raise HTTPException(status_code=500, detail="Could not answer the question. Please try again.") from exc
    saved = history.append_chat({
        "repo_id": repo["id"],
        "question": body.question,
        "answer": result["answer"],
        "retrieval_strategy": result["retrieval_strategy"],
        "note": result["note"],
        "ai_explanation": result["ai_explanation"],
        "chunks": result["chunks"],
    })
    activity.record("chat", f"Asked a question in {repo['name']}.", repo_id=repo["id"])
    return saved


@chat_router.get("/history")
def chat_history(repo_id: str | None = Query(default=None, max_length=12)):
    return {"messages": history.list_chat(repo_id)}


@chat_router.delete("/history")
def clear_history(repo_id: str | None = Query(default=None, max_length=12)):
    removed = history.clear_chat(repo_id)
    return {"deleted": removed}


@bug_router.post("/parse-error")
def parse_error(body: BugRequest):
    from src.diagnosis.error_parser import parse_bug
    from src.diagnosis.models import BugInput
    from dataclasses import asdict

    parsed = parse_bug(_to_bug(body))
    return asdict(parsed)


@bug_router.post("/analyze")
def analyze(body: BugRequest):
    from src.diagnosis.analyzer import analyze_bug
    from src.services.retrieval_runtime import open_retriever

    if not (body.repo_id or "").strip():
        raise HTTPException(status_code=400, detail="Select an indexed repository before analyzing a bug")
    has_content = any(
        str(val or "").strip()
        for val in (
            body.title,
            body.description,
            body.error_message,
            body.exception_type,
            body.stack_trace,
            body.expected_behavior,
            body.actual_behavior,
            body.additional_context,
        )
    )
    if not has_content:
        raise HTTPException(
            status_code=400,
            detail="Provide at least one bug description, error message, exception type, or stack trace.",
        )

    repo = _require_repo(body.repo_id)
    chunks = _require_index(repo)
    retriever, note = open_retriever(Path(repo["persist_dir"]), chunks)
    try:
        report = analyze_bug(_to_bug(body), chunks, retriever=retriever, retrieval_note=note)
    except Exception as exc:
        logger.exception("Bug analysis failed")
        raise HTTPException(status_code=500, detail="Bug analysis failed. Please try again.") from exc
    report["repo_id"] = repo["id"]
    history.save_bug(report)
    activity.record(
        "bug",
        f"Analyzed a bug in {repo['name']}: {report.get('most_likely_symbol_path') or 'no location'}.",
        repo_id=repo["id"],
    )
    return report


@bug_router.get("/samples")
def bug_samples(repo_id: str = Query(max_length=12)):
    from src.services.samples import sample_bugs

    repo = _require_repo(repo_id)
    chunks = _require_index(repo)
    return {"samples": sample_bugs(repo, chunks)}


@bug_router.get("/history")
def bug_history(repo_id: str | None = Query(default=None, max_length=12)):
    return {"reports": history.list_bugs(repo_id)}


@bug_router.get("/{bug_id}")
def get_bug(bug_id: str):
    if not ID_RE.match(bug_id or ""):
        raise HTTPException(status_code=404, detail="Bug report not found")
    report = history.get_bug(bug_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Bug report not found")
    return report


@evaluation_router.post("/run")
def run_eval(include_semantic: bool = False):
    from src.evaluation.runner import default_results_path, run_evaluation

    try:
        result = run_evaluation(include_semantic=include_semantic, results_path=default_results_path())
    except Exception as exc:
        logger.exception("Evaluation failed")
        raise HTTPException(status_code=500, detail="Evaluation failed. Check the server log for details.") from exc
    activity.record("evaluation", "Ran the sample-repository localization comparison.")
    return result


@evaluation_router.get("/results")
def eval_results():
    from src.evaluation.runner import load_results

    data = load_results()
    if data is None:
        return {"status": "not_run", "message": "Evaluation has not been run yet."}
    return data


@evaluation_router.get("/comparison")
def eval_comparison():
    data = eval_results()
    if data.get("status") == "not_run":
        return data
    return {
        "status": "completed",
        "created_at": data.get("created_at"),
        "semantic_search_used": data.get("semantic_search_used"),
        "semantic_note": data.get("semantic_note"),
        "methodology": data.get("methodology"),
        "baseline": data.get("baseline"),
        "proposed": data.get("proposed"),
        "cases": data.get("cases"),
    }


@settings_router.get("")
def read_settings():
    return public_settings()


@settings_router.put("")
def write_settings(body: SettingsPatch):
    payload = body.model_dump(exclude_unset=True)
    try:
        return update_settings(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _to_bug(body: BugRequest):
    from src.diagnosis.models import BugInput

    return BugInput(
        title=body.title,
        description=body.description,
        error_message=body.error_message,
        exception_type=body.exception_type,
        stack_trace=body.stack_trace,
        expected_behavior=body.expected_behavior,
        actual_behavior=body.actual_behavior,
        additional_context=body.additional_context,
    )
