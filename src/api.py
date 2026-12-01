"""
FastAPI Backend for Codebase RAG Assistant.

Provides API endpoints for:
  - POST /api/index: Start async background repository indexing
  - GET  /api/index/{job_id}/status: Track indexing progress
  - POST /api/ask: Retrieve context & synthesize grounded answer
  - GET  /: Serve single-page web UI
"""

from __future__ import annotations

import logging
import os
import pickle
import sys
import threading
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src.ingestion.repo_loader import clone_repo, iter_source_files
from src.parsing.call_graph import build_call_graph
from src.parsing.chunker import chunk_file
from src.retrieval.symbol_index import SymbolIndex
from src.server.routes import (
    bug_router,
    chat_router,
    dashboard_router,
    evaluation_router,
    repo_router,
    settings_router,
)
from src.services import registry
from src.synthesis.llm import resolve_llm_provider, synthesize_answer

load_dotenv()

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)

CHUNKS_CACHE_NAME = "chunks.pkl"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    registry.recover_interrupted_jobs()
    yield


app = FastAPI(
    title="Codebase Intelligence & Bug Root-Cause Analysis API",
    description="Structure-Aware Codebase RAG & Error-Aware Bug Root-Cause Analysis System",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(dashboard_router)
app.include_router(repo_router)
app.include_router(chat_router)
app.include_router(bug_router)
app.include_router(evaluation_router)
app.include_router(settings_router)

# In-memory job state store
# key: job_id -> { "status": "running"|"completed"|"failed", "file_count": int, "chunk_count": int, "error": str | None }
jobs: Dict[str, Dict[str, Any]] = {}
jobs_lock = threading.Lock()


# Request / Response Pydantic models
class IndexRequest(BaseModel):
    repo_url: Optional[str] = None
    repo_path: Optional[str] = None
    persist_dir: str = "./chroma_db"


class IndexResponse(BaseModel):
    job_id: str


class JobStatusResponse(BaseModel):
    job_id: str
    status: str
    file_count: int
    chunk_count: int
    error: Optional[str] = None


class AskRequest(BaseModel):
    question: str
    persist_dir: str = "./chroma_db"
    top_k: int = 6
    no_llm: bool = False
    model: str = "claude-sonnet-4-6"


class AskResponse(BaseModel):
    answer: str
    retrieval_strategy: str
    note: str
    chunks: List[Dict[str, Any]]


def run_indexing_job(job_id: str, repo_url: Optional[str], repo_path: Optional[str], persist_dir_str: str) -> None:
    try:
        if repo_url:
            cloned_dir = Path("./_cloned_repos")
            repo_root = clone_repo(repo_url, cloned_dir)
            repo_name = repo_root.name
        elif repo_path:
            repo_root = Path(repo_path).resolve()
            if not repo_root.exists():
                raise ValueError(f"Path does not exist: {repo_path}")
            repo_name = repo_root.name
        else:
            raise ValueError("Provide either repo_url or repo_path")

        persist_dir = Path(persist_dir_str)
        persist_dir.mkdir(parents=True, exist_ok=True)

        source_files = iter_source_files(repo_root, repo_name)
        with jobs_lock:
            jobs[job_id]["file_count"] = len(source_files)

        all_chunks = []
        for sf in source_files:
            try:
                text = sf.absolute_path.read_text(encoding="utf-8", errors="replace")
                chunks = chunk_file(repo_name, sf.file_path, text)
                all_chunks.extend(chunks)
            except Exception as ex:
                print(f"Error parsing file {sf.file_path}: {ex}", file=sys.stderr)

            with jobs_lock:
                jobs[job_id]["chunk_count"] = len(all_chunks)

        build_call_graph(all_chunks)

        from src.indexing.embeddings import get_embedding_backend
        from src.indexing.vector_store import VectorStore

        embedder = get_embedding_backend()
        store = VectorStore(persist_dir=str(persist_dir), embedding_backend=embedder)
        store.upsert_chunks(all_chunks)

        # Cache the parsed chunks for BM25 symbol index
        with open(persist_dir / CHUNKS_CACHE_NAME, "wb") as f:
            pickle.dump(all_chunks, f)

        with jobs_lock:
            jobs[job_id]["status"] = "completed"
            jobs[job_id]["chunk_count"] = len(all_chunks)

    except Exception as e:
        with jobs_lock:
            jobs[job_id]["status"] = "failed"
            jobs[job_id]["error"] = str(e)


@app.post("/api/index", response_model=IndexResponse)
def api_index(req: IndexRequest, background_tasks: BackgroundTasks):
    if not req.repo_url and not req.repo_path:
        raise HTTPException(status_code=400, detail="Must provide either repo_url or repo_path")

    job_id = uuid.uuid4().hex[:12]
    with jobs_lock:
        jobs[job_id] = {
            "status": "running",
            "file_count": 0,
            "chunk_count": 0,
            "error": None,
        }

    background_tasks.add_task(run_indexing_job, job_id, req.repo_url, req.repo_path, req.persist_dir)
    return IndexResponse(job_id=job_id)


@app.get("/api/index/{job_id}/status", response_model=JobStatusResponse)
def api_index_status(job_id: str):
    with jobs_lock:
        job = jobs.get(job_id)

    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")

    return JobStatusResponse(
        job_id=job_id,
        status=job["status"],
        file_count=job["file_count"],
        chunk_count=job["chunk_count"],
        error=job["error"],
    )


@app.post("/api/ask", response_model=AskResponse)
def api_ask(req: AskRequest):
    persist_dir = Path(req.persist_dir)
    chunks_cache = persist_dir / CHUNKS_CACHE_NAME

    if not chunks_cache.exists():
        raise HTTPException(status_code=400, detail=f"No index found at '{req.persist_dir}'. Please index a repository first.")

    try:
        with open(chunks_cache, "rb") as f:
            chunks = pickle.load(f)

        from src.indexing.embeddings import get_embedding_backend
        from src.indexing.vector_store import VectorStore
        from src.retrieval.retriever import HybridRetriever

        embedder = get_embedding_backend()
        store = VectorStore(persist_dir=str(persist_dir), embedding_backend=embedder)
        symbol_index = SymbolIndex(chunks)
        retriever = HybridRetriever(store, symbol_index)

        result = retriever.retrieve(req.question, top_k=req.top_k)

        active_provider = resolve_llm_provider(model=req.model)

        if req.no_llm or active_provider is None:
            # Formulate clear structured response when LLM synthesis is bypassed or API key is absent
            notice = ""
            if active_provider is None and not req.no_llm:
                notice = "\n\n*(Note: No LLM API key is configured, so raw retrieved context is returned below.)*"

            chunk_summaries = []
            for idx, c in enumerate(result.chunks, 1):
                m = c["metadata"]
                chunk_summaries.append(
                    f"**Chunk #{idx}**: `{m['file_path']}:{m['start_line']}-{m['end_line']}` (`{m.get('symbol_path', '')}`)\n"
                    f"```\n{c['code'][:300]}...\n```"
                )

            answer = (
                f"Retrieved **{len(result.chunks)}** chunks using the **{result.query_type}** strategy ({result.note})."
                f"{notice}\n\n" + "\n\n".join(chunk_summaries)
            )
        else:
            answer = synthesize_answer(req.question, result.chunks, model=req.model, provider=active_provider)

        return AskResponse(
            answer=answer,
            retrieval_strategy=result.query_type,
            note=result.note,
            chunks=result.chunks,
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error executing query: {str(e)}")


# Serve static web frontend
static_dir = Path("./static")
if static_dir.exists():
    app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
def read_root():
    index_file = Path("./static/index.html")
    if index_file.exists():
        return FileResponse(index_file)
    return {"message": "Codebase RAG Assistant API is running. Place static/index.html to view web UI."}
