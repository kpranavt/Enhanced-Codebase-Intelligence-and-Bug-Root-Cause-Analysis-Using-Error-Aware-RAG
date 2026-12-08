"""Integration tests for FastAPI endpoints, VectorStore, and evaluation harness."""

from __future__ import annotations

import io
import json
import sys
import time
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.api import app
from src.evaluation.runner import run_evaluation
from src.indexing.embeddings import EmbeddingBackend
from src.indexing.vector_store import VectorStore
from src.parsing.chunker import chunk_file
from src.retrieval.retriever import HybridRetriever
from src.retrieval.symbol_index import SymbolIndex


class DummyEmbedder(EmbeddingBackend):
    """Deterministic 8-dim local embedder for testing ChromaDB without network downloads."""

    @property
    def dimension(self) -> int:
        return 8

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = []
        for text in texts:
            vec = [0.0] * 8
            for idx, ch in enumerate(text.encode("utf-8")):
                vec[idx % 8] += (ch % 31) / 31.0
            norm = sum(v * v for v in vec) ** 0.5 or 1.0
            vectors.append([v / norm for v in vec])
        return vectors


def _make_zip(entries: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, content in entries.items():
            zf.writestr(name, content)
    return buf.getvalue()


def test_vector_store_clamps_small_and_empty_collections(tmp_path):
    store = VectorStore(str(tmp_path / "vec"), DummyEmbedder())
    assert store.semantic_search("anything", n_results=5) == []

    chunks = chunk_file("repo", "mod.py", "def alpha():\n    return 1\n")
    store.upsert_chunks(chunks)
    hits = store.semantic_search("alpha", n_results=25)
    assert len(hits) == len(chunks)

    retriever = HybridRetriever(store, SymbolIndex(chunks))
    res = retriever.retrieve("alpha", top_k=10)
    assert res.chunks


def test_api_end_to_end_lifecycle_and_edge_cases(tmp_path, monkeypatch):
    data_root = tmp_path / "data"
    empty_repo = tmp_path / "empty_repo"
    empty_repo.mkdir()
    (empty_repo / "README.txt").write_text("no code here", encoding="utf-8")

    monkeypatch.setenv("CODEBASE_RAG_DATA", str(data_root))
    monkeypatch.setenv("REPO_ALLOW_ROOTS", str(tmp_path))
    # Empty (not deleted) so load_dotenv() cannot pull a real key from .env.
    monkeypatch.setenv("GOOGLE_API_KEY", "")

    with TestClient(app) as client:
        # Static UI & health
        assert client.get("/").status_code == 200
        assert client.get("/static/js/app.js").status_code == 200
        assert client.get("/api/health").json() == {"status": "ok"}

        # Evaluation before running
        ev_before = client.get("/api/evaluation/results").json()
        assert ev_before["status"] == "not_run"

        # Invalid inputs
        assert client.post("/api/repositories", json={"path": str(tmp_path / "missing")}).status_code == 400
        assert client.post("/api/repositories/clone", json={"url": "http://insecure.example.com/a/b"}).status_code == 400
        assert client.post("/api/chat", json={"question": "hi", "repo_id": ""}).status_code == 400

        # Zip slip rejection
        bad_zip = _make_zip({"../escape.py": "print(1)"})
        bad_upload = client.post(
            "/api/repositories/upload",
            files={"file": ("bad.zip", bad_zip, "application/zip")},
        )
        assert bad_upload.status_code == 400

        # Valid zip upload with 0 supported files -> empty repository state
        empty_zip = _make_zip({"repo/notes.txt": "plain text"})
        up_res = client.post(
            "/api/repositories/upload",
            files={"file": ("empty_repo.zip", empty_zip, "application/zip")},
        )
        assert up_res.status_code == 200
        empty_id = up_res.json()["id"]
        assert client.post(f"/api/repositories/{empty_id}/index").status_code == 200
        # Indexing loads the embedding model even for an empty repo (several seconds).
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            st = client.get(f"/api/repositories/{empty_id}/index-status").json()
            if st["status"] in {"ready", "completed", "failed", "cancelled"}:
                break
            time.sleep(0.05)
        assert st["status"] in {"ready", "completed"}
        assert st["chunk_count"] == 0

        chat_empty = client.post("/api/chat", json={"repo_id": empty_id, "question": "where is auth?"})
        assert chat_empty.status_code == 200
        assert "does not contain any supported source files" in chat_empty.json()["answer"]

        # Valid sample_repo registration + indexing + explorer + architecture + chat + bug analysis
        sample_path = Path(__file__).resolve().parent.parent / "examples" / "sample_repo"
        add_res = client.post("/api/repositories", json={"path": str(sample_path), "name": "sample"})
        assert add_res.status_code == 200
        repo_id = add_res.json()["id"]

        assert client.post(f"/api/repositories/{repo_id}/index").status_code == 200
        for _ in range(60):
            st = client.get(f"/api/repositories/{repo_id}/index-status").json()
            if st["status"] in {"ready", "completed", "failed", "cancelled"}:
                break
            time.sleep(0.05)
        assert st["status"] in {"ready", "completed"}
        assert st["file_count"] == 8
        assert st["chunk_count"] > 0

        # Repo-aware sample bugs for the Bug Analysis form
        samples = client.get("/api/bugs/samples", params={"repo_id": repo_id}).json()["samples"]
        assert samples and all(s["source"] == "curated" for s in samples)
        assert all("gold_files" not in s for s in samples)

        # Dashboard reflects real counts
        dash = client.get("/api/dashboard").json()
        assert dash["totals"]["files"] == 8
        assert dash["totals"]["functions"] >= 4

        # Code Explorer & traversal protection
        files_res = client.get(f"/api/repositories/{repo_id}/files").json()
        assert len(files_res["files"]) == 8
        assert client.get(f"/api/repositories/{repo_id}/file", params={"path": "../secret.txt"}).status_code == 400
        file_content = client.get(f"/api/repositories/{repo_id}/file", params={"path": "auth/session.py"}).json()
        assert "validate_session_token" in file_content["content"]
        assert len(client.get(f"/api/repositories/{repo_id}/symbols", params={"q": "validate"}).json()["symbols"]) >= 1
        assert len(client.get(f"/api/repositories/{repo_id}/dependencies", params={"symbol": "validate"}).json()["matches"]) >= 1

        # Architecture & call-graph
        arch = client.get(f"/api/repositories/{repo_id}/architecture").json()
        assert any(e["kind"] == "calls" for e in arch["edges"])
        assert any(e["kind"] == "depends_on" for e in arch["edges"])
        cg = client.get(f"/api/repositories/{repo_id}/call-graph").json()
        assert len(cg["edges"]) >= 1

        # Chat without API key falls back cleanly
        chat_res = client.post("/api/chat", json={"repo_id": repo_id, "question": "what calls validate_session_token"})
        assert chat_res.status_code == 200
        chat_data = chat_res.json()
        assert chat_data["ai_explanation"] is False
        assert len(chat_data["chunks"]) >= 1
        assert len(client.get("/api/chat/history", params={"repo_id": repo_id}).json()["messages"]) == 1
        assert client.delete("/api/chat/history", params={"repo_id": repo_id}).json()["deleted"] == 1

        # Empty bug report rejected
        assert client.post("/api/bugs/analyze", json={"repo_id": repo_id}).status_code == 400

        # Parse & analyze real bug
        bug_payload = {
            "repo_id": repo_id,
            "title": "Missing store crash",
            "error_message": "'NoneType' object has no attribute 'get'",
            "exception_type": "AttributeError",
            "stack_trace": 'File "auth/session.py", line 28, in validate_session_token\nAttributeError: \'NoneType\' object has no attribute \'get\'',
        }
        parsed_res = client.post("/api/bugs/parse-error", json=bug_payload)
        assert parsed_res.status_code == 200
        assert parsed_res.json()["exception_type"] == "AttributeError"

        bug_res = client.post("/api/bugs/analyze", json=bug_payload)
        assert bug_res.status_code == 200
        bug_data = bug_res.json()
        assert bug_data["most_likely_file"] == "auth/session.py"
        assert bug_data["most_likely_symbol"] == "validate_session_token"
        assert bug_data["ai_explanation"] is False
        assert len(client.get("/api/bugs/history", params={"repo_id": repo_id}).json()["reports"]) == 1
        assert client.get(f"/api/bugs/{bug_data['id']}").status_code == 200

        # Settings security & updates
        settings_get = client.get("/api/settings").json()
        assert not any("key" in name.lower() for name in settings_get)
        # The model is fixed server-side; no LLM choices are exposed or editable.
        assert not any(name in settings_get for name in ("llm_provider", "llm_model", "temperature", "max_tokens"))
        # API keys are never accepted or echoed through the settings API.
        client.put("/api/settings", json={"google_api_key": "secret-value"})
        assert "secret-value" not in client.get("/api/settings").text
        settings_put = client.put("/api/settings", json={"top_k": 8, "llm_provider": "openai", "llm_model": "x"}).json()
        assert settings_put["top_k"] == 8
        assert "llm_provider" not in settings_put and "llm_model" not in settings_put

        # Evaluation run & comparison
        ev_run = client.post("/api/evaluation/run").json()
        assert ev_run["status"] == "completed"
        assert ev_run["proposed"]["mrr"] >= ev_run["baseline"]["mrr"]
        assert ev_run["proposed"]["top1_accuracy"] >= ev_run["baseline"]["top1_accuracy"]
        assert client.get("/api/evaluation/comparison").json()["status"] == "completed"

        # Indexing failure when repo folder disappears
        gone_dir = tmp_path / "gone_repo"
        gone_dir.mkdir()
        gone_id = client.post("/api/repositories", json={"path": str(gone_dir)}).json()["id"]
        gone_dir.rmdir()
        client.post(f"/api/repositories/{gone_id}/index")
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            st_gone = client.get(f"/api/repositories/{gone_id}/index-status").json()
            if st_gone["status"] in {"completed", "failed", "cancelled"}:
                break
            time.sleep(0.05)
        assert st_gone["status"] == "failed"

        # Demo reset clears history and activity but keeps repositories
        reset = client.post("/api/demo/reset").json()
        assert reset["bug_reports"] >= 1 and reset["chat_messages"] >= 1
        assert client.get("/api/bugs/history").json()["reports"] == []
        assert client.get("/api/dashboard").json()["recent_activity"] == []
        assert client.get(f"/api/repositories/{repo_id}").status_code == 200

        # Delete repositories cleanly
        assert client.delete(f"/api/repositories/{repo_id}").json()["deleted"] is True
        assert client.delete(f"/api/repositories/{empty_id}").json()["deleted"] is True


def test_evaluation_runner_direct(tmp_path):
    out = tmp_path / "eval.json"
    res = run_evaluation(include_semantic=False, results_path=out)
    assert out.exists()
    loaded = json.loads(out.read_text(encoding="utf-8"))
    assert loaded["case_count"] == len(res["cases"])
    assert res["proposed"]["mrr"] >= res["baseline"]["mrr"]
