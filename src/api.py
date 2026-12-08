"""
FastAPI backend for the Codebase Intelligence & Bug Root-Cause Analysis app.

All API endpoints live in the routers under src/server/routes.py. This module
wires them together, recovers interrupted indexing jobs on startup, and serves
the single-page web UI.
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from src.server.routes import (
    bug_router,
    chat_router,
    dashboard_router,
    evaluation_router,
    repo_router,
    settings_router,
)
from src.server.security import SecurityMiddleware
from src.services import registry

load_dotenv()

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)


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

app.add_middleware(SecurityMiddleware)

# The UI is served from this same server; only allow other local origins.
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(dashboard_router)
app.include_router(repo_router)
app.include_router(chat_router)
app.include_router(bug_router)
app.include_router(evaluation_router)
app.include_router(settings_router)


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
