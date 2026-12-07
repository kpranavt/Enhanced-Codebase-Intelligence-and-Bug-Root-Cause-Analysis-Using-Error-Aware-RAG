"""Grounded answer synthesis using Google's Gemini API."""

from __future__ import annotations

import json
import logging
import os
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a senior engineer explaining a codebase to a teammate.
You will be given the developer's question and retrieved code chunks, each
labeled with its file path and line range.

Rules:
- Ground every factual claim in the provided chunks. Cite file and line range.
- Distinguish code facts from inferences about intent.
- If evidence is insufficient, say so instead of guessing.
- Be concise and present flows in call order when available.
"""


def _format_chunks_for_prompt(chunks: list[dict]) -> str:
    blocks = []
    for chunk in chunks:
        meta = chunk["metadata"]
        header = f"[{meta['file_path']}:{meta['start_line']}-{meta['end_line']}] {meta.get('symbol_path', '')}"
        doc = f"\n# {meta['docstring']}" if meta.get("docstring") else ""
        blocks.append(f"{header}{doc}\n```{meta.get('language', '')}\n{chunk['code']}\n```")
    return "\n\n".join(blocks)


# Explanations always come from Gemini, configured only through the server's
# .env file. Nothing about the model is exposed to, or chosen from, the UI.
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
# HTTP codes that mean "this model cannot serve the request right now":
# retired for this key (404) or temporarily overloaded (429/503).
_FALLBACK_STATUS = {404, 429, 503}
# Fast models tried, in order, after the configured one cannot answer.
_FALLBACK_MODELS = ("gemini-3.5-flash-lite", "gemini-flash-lite-latest", "gemini-3.1-flash-lite")
TEMPERATURE = 0.2
MAX_OUTPUT_TOKENS = 1400


def _load_env() -> None:
    from dotenv import load_dotenv

    load_dotenv()


def gemini_model() -> str:
    _load_env()
    model = os.getenv("GEMINI_MODEL", "").strip()
    return model if model.startswith("gemini-") else DEFAULT_GEMINI_MODEL


def explanation_available() -> bool:
    """True when GOOGLE_API_KEY is set, so explanations can be generated."""
    _load_env()
    return bool(os.getenv("GOOGLE_API_KEY", "").strip())


class _GeminiHTTPError(Exception):
    def __init__(self, code: int, detail: str):
        super().__init__(f"Gemini request failed (HTTP {code}): {detail[:500]}")
        self.code = code


def _post(model: str, body: dict, api_key: str) -> dict:
    endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    request = Request(
        endpoint,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        method="POST",
    )
    try:
        with urlopen(request, timeout=90) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        raise _GeminiHTTPError(exc.code, exc.read().decode("utf-8", errors="replace")) from exc
    except URLError as exc:
        raise RuntimeError(f"Gemini could not be reached: {exc.reason}") from exc


def _post_with_fallback(model: str, body: dict, api_key: str) -> dict:
    """Try the configured model, then fast fallbacks; retry busy ones once."""
    candidates = list(dict.fromkeys([model, *_FALLBACK_MODELS]))
    last_error: _GeminiHTTPError | None = None
    for attempt in range(2):
        busy: list[str] = []
        for name in candidates:
            try:
                return _post(name, body, api_key)
            except _GeminiHTTPError as exc:
                if exc.code not in _FALLBACK_STATUS:
                    raise RuntimeError(str(exc)) from exc
                last_error = exc
                if exc.code != 404:
                    busy.append(name)
                logger.warning("Gemini model %s unavailable (HTTP %s)", name, exc.code)
        candidates = busy
        if not candidates:
            break
        if attempt == 0:
            time.sleep(2)
    raise RuntimeError(str(last_error)) from last_error


def generate_text(
    *,
    system: str,
    prompt: str,
    json_output: bool = False,
) -> str:
    """Call Gemini's REST generateContent endpoint without exposing the key to the UI."""
    _load_env()
    model = gemini_model()
    api_key = os.getenv("GOOGLE_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Gemini is not configured")

    generation_config: dict = {
        "temperature": TEMPERATURE,
        "maxOutputTokens": MAX_OUTPUT_TOKENS,
    }
    if json_output:
        generation_config["responseMimeType"] = "application/json"
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": generation_config,
    }
    result = _post_with_fallback(model, body, api_key)

    candidates = result.get("candidates") or []
    parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
    text = "".join(part.get("text", "") for part in parts if isinstance(part, dict))
    if not text:
        raise RuntimeError("Gemini returned no text for this request")
    return text


def synthesize_answer(question: str, retrieved_chunks: list[dict]) -> str:
    if not explanation_available():
        raise RuntimeError("Gemini is not configured")
    prompt = (
        f"Question: {question}\n\nRetrieved code chunks:\n\n"
        f"{_format_chunks_for_prompt(retrieved_chunks)}\n\n"
        "Answer the question using only the chunks above."
    )
    return generate_text(system=SYSTEM_PROMPT, prompt=prompt)
