"""Sample bug reports for the Bug Analysis form, matched to the active repository.

Curated samples come from evaluation/demo_samples.json (keyed by repository
name) and evaluation/cases.json (for the bundled sample_repo). For any other
repository, one sample is generated from a real function in its index so the
demo always points at code that exists.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from src.parsing.chunker import CodeChunk

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEMO_SAMPLES = PROJECT_ROOT / "evaluation" / "demo_samples.json"
SAMPLE_REPO_CASES = PROJECT_ROOT / "evaluation" / "cases.json"
FORM_FIELDS = (
    "title", "description", "error_message", "exception_type", "stack_trace",
    "expected_behavior", "actual_behavior", "additional_context",
)


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def curated_cases(*names: str) -> list[dict]:
    """Labeled cases (with gold answers) for a repository, by display or folder name."""
    data = _read_json(DEMO_SAMPLES) or {}
    for name in filter(None, names):
        if name == "sample_repo":
            return list(_read_json(SAMPLE_REPO_CASES) or [])
        if data.get(name):
            return list(data[name])
    return []


def _public(case: dict, source: str) -> dict:
    sample = {field: str(case.get(field) or "") for field in FORM_FIELDS}
    sample["id"] = case.get("id") or sample["title"]
    sample["source"] = source
    return sample


def sample_bugs(repo: dict, chunks: list[CodeChunk]) -> list[dict]:
    folder = Path(repo.get("repo_root") or "").name
    cases = curated_cases(repo.get("name") or "", folder)
    # Keep the demo list short: the first cases of each kind are the clearest.
    samples = [_public(case, "curated") for case in cases[:6]]
    if not samples:
        generated = generated_sample(chunks)
        if generated:
            samples.append(generated)
    return samples


# self.<attribute>.<method>( : an attribute that may be None at runtime.
_ATTR = re.compile(r"\b(self\.[A-Za-z_]\w*)\.([A-Za-z_]\w*)\(")


def generated_sample(chunks: list[CodeChunk]) -> dict | None:
    """Build an AttributeError report pointing at a real Python method."""
    candidates = [
        c for c in chunks
        if c.language == "python"
        and c.node_type in {"function_definition", "decorated_definition"}
        and "test" not in c.file_path.lower()
        and not c.symbol_name.startswith("__")
    ]
    best = None
    for chunk in sorted(candidates, key=lambda c: (-len(c.called_by), c.file_path, c.start_line)):
        lines = chunk.code.splitlines()
        for offset, line in enumerate(lines[1:], start=1):
            match = _ATTR.search(line)
            if match and not line.strip().startswith(("#", "def ", "return f\"", "logger.", "print(")):
                best = (chunk, offset, line.strip(), match.group(1), match.group(2))
                break
        if best:
            break
    if not best:
        return None
    chunk, offset, line, owner, attr = best
    line_no = chunk.start_line + offset
    caller = next((c for c in chunks if chunk.symbol_name in (c.calls or [])), None)
    frames = []
    if caller:
        frames.append(f'  File "{caller.file_path}", line {caller.start_line + 1}, in {caller.symbol_name}\n    {chunk.symbol_name}(...)')
    frames.append(f'  File "{chunk.file_path}", line {line_no}, in {chunk.symbol_name}\n    {line}')
    error = f"'NoneType' object has no attribute '{attr}'"
    return {
        "id": f"generated-{chunk.chunk_id}",
        "title": f"{chunk.symbol_name} crashes with AttributeError",
        "description": f"Calling {chunk.symbol_path} fails because {owner} is None at runtime.",
        "error_message": error,
        "exception_type": "AttributeError",
        "stack_trace": "Traceback (most recent call last):\n" + "\n".join(frames) + f"\nAttributeError: {error}",
        "expected_behavior": f"{chunk.symbol_name} handles a missing {owner} or it is initialized before use.",
        "actual_behavior": f"Raises AttributeError on {owner}.{attr}.",
        "additional_context": "Sample generated from this repository's indexed code.",
        "source": "generated",
    }
