"""HTTP-level protections: security headers, request size limits, and rate limits."""

from __future__ import annotations

import os
import re
import threading
import time
from collections import defaultdict, deque

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

# Repository and report ids are 12 lowercase hex characters.
ID_PATTERN = r"^[a-f0-9]{12}$"
ID_RE = re.compile(ID_PATTERN)

# The UI loads React, Tailwind, Babel, highlight.js, marked, and DOMPurify from
# pinned CDN URLs. Babel compiles JSX in the browser, which needs 'unsafe-eval'.
_CDN = "https://unpkg.com https://cdnjs.cloudflare.com https://cdn.tailwindcss.com https://cdn.jsdelivr.net"
CONTENT_SECURITY_POLICY = "; ".join([
    "default-src 'self'",
    f"script-src 'self' 'unsafe-inline' 'unsafe-eval' {_CDN}",
    f"style-src 'self' 'unsafe-inline' https://fonts.googleapis.com {_CDN}",
    "font-src 'self' https://fonts.gstatic.com data:",
    "img-src 'self' data: https://fastapi.tiangolo.com",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
])

SECURITY_HEADERS = {
    "Content-Security-Policy": CONTENT_SECURITY_POLICY,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    "Cross-Origin-Opener-Policy": "same-origin",
}

# JSON bodies are small; zip uploads have their own limit (MAX_ZIP_MB).
MAX_JSON_BYTES = 512 * 1024


def _upload_limit() -> int:
    try:
        megabytes = int(os.getenv("MAX_ZIP_MB", "40"))
    except ValueError:
        megabytes = 40
    return (max(1, min(megabytes, 200)) + 1) * 1024 * 1024


# (method, path prefix) -> (max requests, window seconds). Expensive actions only.
RATE_LIMITS = {
    ("POST", "/api/chat"): (30, 60),
    ("POST", "/api/bugs/analyze"): (30, 60),
    ("POST", "/api/repositories/clone"): (6, 60),
    ("POST", "/api/repositories/upload"): (6, 60),
    ("POST", "/api/evaluation/run"): (6, 60),
    ("POST", "/api/repositories/"): (12, 60),  # start / cancel indexing
}


class _Limiter:
    def __init__(self) -> None:
        self._hits: dict[tuple[str, str], deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: tuple[str, str], limit: int, window: int) -> tuple[bool, int]:
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] > window:
                hits.popleft()
            if len(hits) >= limit:
                return False, max(1, int(window - (now - hits[0])))
            hits.append(now)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = _Limiter()


def _rate_rule(method: str, path: str):
    for (rule_method, prefix), rule in RATE_LIMITS.items():
        if method != rule_method:
            continue
        if prefix.endswith("/") and path.startswith(prefix) and path.endswith(("/index", "/index/cancel")):
            return prefix, rule
        if path == prefix:
            return prefix, rule
    return None


class SecurityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        method = request.method.upper()

        if method in {"POST", "PUT", "PATCH"}:
            limit = _upload_limit() if path == "/api/repositories/upload" else MAX_JSON_BYTES
            length = request.headers.get("content-length")
            if length is not None:
                try:
                    too_big = int(length) > limit
                except ValueError:
                    return self._secure(JSONResponse({"detail": "Invalid Content-Length header"}, status_code=400))
                if too_big:
                    return self._secure(JSONResponse(
                        {"detail": f"Request is too large (limit {limit // 1024} KB)."}, status_code=413,
                    ))

        if os.getenv("RATE_LIMIT_DISABLED", "").lower() not in {"1", "true", "yes"}:
            rule = _rate_rule(method, path)
            if rule:
                prefix, (max_hits, window) = rule
                client = request.client.host if request.client else "local"
                allowed, retry = limiter.allow((client, prefix), max_hits, window)
                if not allowed:
                    response = JSONResponse(
                        {"detail": f"Too many requests. Please wait {retry} seconds and try again."},
                        status_code=429,
                    )
                    response.headers["Retry-After"] = str(retry)
                    return self._secure(response)

        response = await call_next(request)
        return self._secure(response)

    @staticmethod
    def _secure(response: Response) -> Response:
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        return response
