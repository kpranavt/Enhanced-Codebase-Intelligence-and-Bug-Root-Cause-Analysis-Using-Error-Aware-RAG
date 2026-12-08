"""Runtime settings that are safe to edit from the UI.

API keys are never stored here. They stay in the process environment.
"""

from __future__ import annotations

import json
import os
import re
import threading
from copy import deepcopy
from pathlib import Path

from src.services.paths import data_dir

_LOCK = threading.Lock()

DEFAULT_WEIGHTS = {
    "semantic": 0.20,
    "keyword": 0.13,
    "stack_trace": 0.26,
    "symbol_match": 0.15,
    "file_relevance": 0.11,
    "dependency": 0.07,
    "structural": 0.08,
}

DEFAULT_SETTINGS = {
    "top_k": 6,
    "expansion_depth": 1,
    "max_related_functions": 6,
    "max_context_chunks": 12,
    "max_context_tokens": 6000,
    "embedding_backend": "local",
    "local_embedding_model": "",
    "ranking_weights": DEFAULT_WEIGHTS,
}

SECRET_FIELDS = {
    "api_key", "GOOGLE_API_KEY", "google_api_key",
}


def settings_path() -> Path:
    return data_dir() / "settings.json"


def get_settings() -> dict:
    with _LOCK:
        stored = {}
        path = settings_path()
        if path.exists():
            try:
                stored = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                stored = {}
        merged = deepcopy(DEFAULT_SETTINGS)
        if isinstance(stored, dict):
            for key, value in stored.items():
                if key in SECRET_FIELDS:
                    continue
                if key in merged:
                    merged[key] = value
        weights = dict(DEFAULT_WEIGHTS)
        raw_weights = merged.get("ranking_weights") or {}
        if isinstance(raw_weights, dict):
            for name in DEFAULT_WEIGHTS:
                if name in raw_weights:
                    weights[name] = float(raw_weights[name])
        merged["ranking_weights"] = weights
        if merged.get("embedding_backend") != "local":
            merged["embedding_backend"] = "local"
        return merged


def update_settings(patch: dict) -> dict:
    if not isinstance(patch, dict):
        raise ValueError("Settings must be an object")
    rejected = SECRET_FIELDS.intersection(patch.keys())
    if rejected:
        raise ValueError("Set API keys in the environment or a local .env file, not in settings")

    current = get_settings()
    for key, value in patch.items():
        if key not in DEFAULT_SETTINGS:
            continue
        if key == "ranking_weights":
            if not isinstance(value, dict):
                raise ValueError("ranking_weights must be an object")
            weights = dict(current["ranking_weights"])
            for name, weight in value.items():
                if name not in DEFAULT_WEIGHTS:
                    raise ValueError(f"Unknown ranking weight '{name}'")
                number = float(weight)
                if number < 0:
                    raise ValueError("Ranking weights must be zero or positive")
                weights[name] = number
            if sum(weights.values()) <= 0:
                raise ValueError("At least one ranking weight must be positive")
            current["ranking_weights"] = weights
            continue
        current[key] = _coerce(key, value)

    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with _LOCK:
        tmp.write_text(json.dumps(current, indent=2), encoding="utf-8")
        tmp.replace(path)
    from src.indexing.embeddings import clear_embedding_cache

    clear_embedding_cache()
    return get_settings()


def public_settings() -> dict:
    """Public settings without revealing whether a secret is configured."""
    settings = get_settings()
    backend = settings.get("embedding_backend") or os.getenv("EMBEDDING_BACKEND", "local")
    if backend != "local":
        backend = "local"
    return {
        **settings,
        "effective_embedding_backend": backend,
        "effective_local_embedding_model": settings.get("local_embedding_model")
        or os.getenv("LOCAL_EMBEDDING_MODEL", "all-MiniLM-L6-v2"),
    }


def normalize_weights(weights: dict | None = None) -> dict[str, float]:
    raw = dict(DEFAULT_WEIGHTS)
    raw.update(weights or get_settings()["ranking_weights"])
    cleaned = {}
    for name in DEFAULT_WEIGHTS:
        try:
            cleaned[name] = max(0.0, float(raw.get(name, 0.0)))
        except (TypeError, ValueError):
            cleaned[name] = 0.0
    total = sum(cleaned.values())
    if total <= 0:
        total = sum(DEFAULT_WEIGHTS.values())
        cleaned = dict(DEFAULT_WEIGHTS)
    return {name: value / total for name, value in cleaned.items()}


def _coerce(key: str, value):
    integers = {
        "top_k",
        "expansion_depth",
        "max_related_functions",
        "max_context_chunks",
        "max_context_tokens",
    }
    if key in integers:
        number = int(value)
        bounds = {
            "top_k": (1, 20),
            "expansion_depth": (0, 3),
            "max_related_functions": (0, 20),
            "max_context_chunks": (1, 30),
            "max_context_tokens": (500, 20000),
        }
        low, high = bounds[key]
        if not low <= number <= high:
            raise ValueError(f"{key} must be between {low} and {high}")
        return number
    if key == "embedding_backend":
        text = str(value).strip().lower()
        if text not in {"", "local"}:
            raise ValueError("embedding_backend must be 'local' or empty")
        return text
    if key == "local_embedding_model":
        # A Hugging Face model id such as "all-MiniLM-L6-v2" or "org/model".
        # Local paths are refused so settings cannot load files from disk.
        text = str(value).strip()
        if len(text) > 120:
            raise ValueError(f"{key} is too long")
        if text and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*(/[A-Za-z0-9][A-Za-z0-9._-]*)?", text):
            raise ValueError("local_embedding_model must be a model name like all-MiniLM-L6-v2 or org/model")
        if ".." in text:
            raise ValueError("local_embedding_model must be a model name, not a path")
        return text
    raise ValueError(f"Cannot update {key}")
