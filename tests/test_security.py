from __future__ import annotations

import io
import stat
import zipfile

import pytest
from fastapi.testclient import TestClient

from src.api import app
from src.services import sources
from src.services.settings import update_settings


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CODEBASE_RAG_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("GOOGLE_API_KEY", "")
    monkeypatch.setenv("RATE_LIMIT_DISABLED", "1")
    with TestClient(app) as c:
        yield c


def test_security_headers_present(client):
    r = client.get("/api/health")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert "default-src 'self'" in r.headers["Content-Security-Policy"]


def test_oversized_json_rejected(client):
    body = b'{"repo_id":"' + b"a" * (600 * 1024) + b'"}'
    r = client.post("/api/chat", content=body, headers={"Content-Type": "application/json"})
    assert r.status_code == 413


@pytest.mark.parametrize("bad", ["../../etc", "ABCDEF123456", "zzzzzzzzzzzz", "abc"])
def test_bad_repo_id_is_404(client, bad):
    assert client.get(f"/api/repositories/{bad}").status_code in (404, 422)


@pytest.mark.parametrize("url", [
    "https://evil.example.com/a/b", "https://github.com/a/b?x=1", "https://user@github.com/a/b",
    "http://github.com/a/b", "https://github.com/a", "https://github.com/a/b;rm -rf",
])
def test_clone_url_rejected(url):
    with pytest.raises(ValueError):
        sources.validate_git_url(url)


def test_clone_url_allowed():
    assert sources.validate_git_url("https://github.com/owner/repo.git") == "https://github.com/owner/repo.git"


def test_embedding_model_name_validated(tmp_path, monkeypatch):
    monkeypatch.setenv("CODEBASE_RAG_DATA", str(tmp_path / "data"))
    for bad in ["../../secret", "a b", "x;y"]:
        with pytest.raises(ValueError):
            update_settings({"local_embedding_model": bad})


def test_zip_symlink_and_traversal_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("CODEBASE_RAG_DATA", str(tmp_path / "data"))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        info = zipfile.ZipInfo("repo/link")
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        zf.writestr(info, "/etc/passwd")
    with pytest.raises(ValueError):
        sources.extract_zip(buf.getvalue(), "x.zip")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("../escape.py", "x=1")
    with pytest.raises(ValueError):
        sources.extract_zip(buf.getvalue(), "x.zip")
