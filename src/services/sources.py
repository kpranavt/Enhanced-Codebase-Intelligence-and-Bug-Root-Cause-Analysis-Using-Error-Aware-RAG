"""Validate GitHub URLs and zip uploads before anything is written."""

from __future__ import annotations

import os
import re
import uuid
import zipfile
from pathlib import Path

from src.ingestion.repo_loader import clone_repo
from src.services.paths import data_dir

GIT_URL = re.compile(r"^https://(?P<host>[A-Za-z0-9.-]+)/(?P<owner>[A-Za-z0-9._-]+)/(?P<repo>[A-Za-z0-9._-]+?)(?:\.git)?/?$")
DEFAULT_CLONE_HOSTS = {"github.com", "gitlab.com", "bitbucket.org"}
MAX_FILES = 4000
COPY_CHUNK = 1024 * 1024


def allowed_clone_hosts() -> set[str]:
    extra = {h.strip().lower() for h in os.getenv("CLONE_ALLOWED_HOSTS", "").split(",") if h.strip()}
    return DEFAULT_CLONE_HOSTS | extra


def max_zip_bytes() -> int:
    try:
        megabytes = int(os.getenv("MAX_ZIP_MB", "40"))
    except ValueError:
        megabytes = 40
    return max(1, min(megabytes, 200)) * 1024 * 1024


def validate_git_url(url: str) -> str:
    text = (url or "").strip()
    if any(char in text for char in " ;|&$`<>\\'\"\n\r\t@?#%"):
        raise ValueError("The Git URL contains characters that are not allowed")
    match = GIT_URL.match(text)
    if not match:
        raise ValueError("Enter a repository URL like https://github.com/owner/repo")
    host = match.group("host").lower()
    if host not in allowed_clone_hosts():
        hosts = ", ".join(sorted(allowed_clone_hosts()))
        raise ValueError(f"Only repositories on {hosts} can be cloned")
    if match.group("owner") in {".", ".."} or match.group("repo") in {".", ".."}:
        raise ValueError("Enter a repository URL like https://github.com/owner/repo")
    return text.rstrip("/")


def clone_github(url: str) -> Path:
    clean = validate_git_url(url)
    parts = [p for p in clean.split("/") if p]
    namespace = parts[-2] if len(parts) >= 2 else "repo"
    return clone_repo(clean, data_dir() / "clones" / namespace)


def extract_zip(payload: bytes, original_name: str) -> tuple[Path, Path, str]:
    """Extract a zip into the data directory. Returns (repo_root, upload_root, display_name)."""
    if len(payload) > max_zip_bytes():
        raise ValueError(f"Zip uploads must be {max_zip_bytes() // (1024 * 1024)} MB or smaller")
    if not payload.startswith(b"PK"):
        raise ValueError("Upload a .zip archive of the repository")
    upload_id = uuid.uuid4().hex[:12]
    container = data_dir() / "uploads" / upload_id
    extracted = container / "extracted"
    extracted.mkdir(parents=True, exist_ok=True)
    archive_path = container / "upload.zip"
    archive_path.write_bytes(payload)
    try:
        _safe_extract(archive_path, extracted)
    except Exception:
        # Leave nothing behind if the archive is hostile or unreadable.
        import shutil
        shutil.rmtree(container, ignore_errors=True)
        raise
    root = _single_root(extracted)
    name = Path(original_name or "repository").stem or "repository"
    return root, container, name


def _safe_extract(archive_path: Path, dest: Path) -> None:
    dest_resolved = dest.resolve()
    total = 0
    count = 0
    written = 0
    limit = max_zip_bytes() * 4
    with zipfile.ZipFile(archive_path) as archive:
        for info in archive.infolist():
            name = info.filename.replace("\\", "/")
            if not name or name.endswith("/"):
                continue
            parts = Path(name).parts
            if name.startswith("/") or any(part in {"..", ""} for part in parts):
                raise ValueError("The zip archive contains an unsafe path")
            count += 1
            total += info.file_size
            if count > MAX_FILES or total > limit:
                raise ValueError("The zip archive is too large to index")
            target = (dest_resolved / Path(*parts)).resolve()
            if not str(target).lower().startswith(str(dest_resolved).lower() + os.sep) and target != dest_resolved:
                raise ValueError("The zip archive contains an unsafe path")
            # Symbolic links inside an archive could point outside the folder.
            mode = (info.external_attr >> 16) & 0o170000
            if mode == 0o120000:
                raise ValueError("The zip archive contains a symbolic link, which is not allowed")
            target.parent.mkdir(parents=True, exist_ok=True)
            # Count the bytes actually written: declared sizes can be forged (zip bombs).
            written_here = 0
            with archive.open(info) as source, open(target, "wb") as output:
                while True:
                    block = source.read(COPY_CHUNK)
                    if not block:
                        break
                    written_here += len(block)
                    written += len(block)
                    if written > limit:
                        raise ValueError("The zip archive is too large to index")
                    output.write(block)


def _single_root(extracted: Path) -> Path:
    children = [path for path in extracted.iterdir() if path.name != "__MACOSX" and not path.name.startswith(".")]
    if len(children) == 1 and children[0].is_dir():
        return children[0]
    return extracted
