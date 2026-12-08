"""Unit tests for the error-aware bug root-cause analysis pipeline."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.diagnosis.analyzer import analyze_bug
from src.diagnosis.error_parser import MAX_FRAMES_KEPT, parse_bug
from src.diagnosis.expansion import expand_related
from src.diagnosis.models import BugInput
from src.diagnosis.query_enrichment import MAX_QUERY_CHARS, build_enriched_query
from src.diagnosis.ranker import rank_locations
from src.diagnosis.report import apply_llm_narrative
from src.parsing.call_graph import build_call_graph
from src.parsing.chunker import chunk_file

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "examples" / "sample_repo"


def _sample_chunks():
    chunks = []
    for rel in ("api/middleware.py", "auth/session.py"):
        text = (SAMPLE_DIR / rel).read_text(encoding="utf-8")
        chunks.extend(chunk_file("sample_repo", rel, text))
    build_call_graph(chunks)
    return chunks


def test_parse_python_and_js_and_java_and_go_stack_traces():
    py_bug = BugInput(
        title="Users fail token validation",
        description="Calling `SessionManager.validate_session_token` fails when store is None.",
        stack_trace=(
            'Traceback (most recent call last):\n'
            '  File "/venv/lib/python3.12/site-packages/starlette/routing.py", line 73, in app\n'
            '  File "api/middleware.py", line 10, in auth_required\n'
            '  File "auth/session.py", line 28, in validate_session_token\n'
            "AttributeError: 'NoneType' object has no attribute 'get'\n"
        ),
    )
    parsed = parse_bug(py_bug)
    assert parsed.exception_type == "AttributeError"
    assert parsed.error_message == "'NoneType' object has no attribute 'get'"
    assert "api/middleware.py" in parsed.files
    assert "auth/session.py" in parsed.files
    # site-packages noise is excluded when project frames exist
    assert all("site-packages" not in f for f in parsed.files)
    # Multi-hump CamelCase class extracted, prose word "Users" ignored
    assert "SessionManager" in parsed.classes
    assert "Users" not in parsed.classes
    assert "validate_session_token" in parsed.functions

    js_parsed = parse_bug(BugInput(
        stack_trace="TypeError: Cannot read properties of undefined\n    at AuthController.login (src/auth/controller.ts:42:13)"
    ))
    assert js_parsed.exception_type == "TypeError"
    assert "src/auth/controller.ts" in js_parsed.files

    java_parsed = parse_bug(BugInput(
        stack_trace="java.lang.NullPointerException: missing user\n\tat com.app.SessionService.verify(SessionService.java:88)"
    ))
    assert java_parsed.exception_type == "NullPointerException"
    assert "SessionService.java" in java_parsed.files
    assert "verify" in java_parsed.functions

    go_parsed = parse_bug(BugInput(
        stack_trace="panic: nil pointer dereference\n\nmain.handleAuth(0x1)\n\tserver/auth.go:42 +0x1a"
    ))
    assert go_parsed.exception_type == "Panic"
    assert "server/auth.go" in go_parsed.files
    assert "handleAuth" in go_parsed.functions


def test_large_stack_trace_truncation_and_malformed_report():
    frames = "\n".join(
        f'  File "pkg/mod_{i}.py", line {i + 1}, in func_{i}' for i in range(40)
    )
    parsed = parse_bug(BugInput(stack_trace=f"Traceback (most recent call last):\n{frames}\nValueError: bad"))
    assert parsed.stack_truncated is True
    assert parsed.stack_frame_count == 40
    assert len(parsed.frames) == MAX_FRAMES_KEPT
    assert parsed.frames[0].function == "func_0"
    assert parsed.frames[-1].function == "func_39"

    malformed = parse_bug(BugInput(title="   ", description="??? ### ---", stack_trace="not a real trace"))
    assert malformed.frames == []
    assert malformed.exception_type is None


def test_query_enrichment_omits_full_stack_and_stays_bounded():
    stack = "\n".join(f'  File "app/f{i}.py", line {i}, in step_{i}' for i in range(50))
    bug = BugInput(
        title="Token crash",
        description="Validation crashes " + ("extra " * 200),
        error_message="Signature verification failed",
        exception_type="InvalidTokenError",
        stack_trace=stack,
        expected_behavior="Return False",
        actual_behavior="Raises InvalidTokenError",
    )
    parsed = parse_bug(bug)
    query = build_enriched_query(bug, parsed)
    assert len(query) <= MAX_QUERY_CHARS
    assert "Traceback" not in query
    assert "InvalidTokenError" in query
    assert "Signature verification failed" in query
    assert "step_49" not in query  # capped functions, full trace excluded


def test_ranker_uses_line_ranges_structural_signals_and_weights():
    chunks = _sample_chunks()
    bug = BugInput(
        title="Null store crash",
        error_message="'NoneType' object has no attribute 'get'",
        exception_type="AttributeError",
        stack_trace='  File "auth/session.py", line 28, in validate_session_token\nAttributeError: \'NoneType\' object has no attribute \'get\'',
    )
    parsed = parse_bug(bug)
    candidates = [{"id": c.chunk_id, "code": c.code, "metadata": c.to_metadata()} for c in chunks]
    ranked = rank_locations(candidates, parsed)
    assert ranked[0].symbol_name == "validate_session_token"
    assert ranked[0].signals["stack_trace"] == 1.0
    assert ranked[0].signals["structural"] == 1.0
    assert sum(ranked[0].contributions.values()) > 0


def test_dependency_expansion_respects_limits_and_includes_parent_context():
    chunks = _sample_chunks()
    bug = BugInput(
        title="Null store crash",
        stack_trace='  File "auth/session.py", line 28, in validate_session_token\nAttributeError: NoneType',
    )
    parsed = parse_bug(bug)
    candidates = [{"id": c.chunk_id, "code": c.code, "metadata": c.to_metadata()} for c in chunks]
    ranked = rank_locations(candidates, parsed)
    related = expand_related([ranked[0]], chunks, depth=1, max_functions=4)
    related_paths = {item["metadata"]["symbol_path"] for item in related}
    assert "auth_required" in related_paths
    assert "SessionManager.__init__" in related_paths
    assert len({item["id"] for item in related}) == len(related)


def test_analyze_bug_report_structure_and_hallucination_guard(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "")
    chunks = _sample_chunks()
    report = analyze_bug(
        BugInput(
            title="Invalid token",
            description="Bad token rejected",
            error_message="Signature verification failed",
            exception_type="InvalidTokenError",
            stack_trace='  File "auth/session.py", line 25, in validate_session_token',
        ),
        chunks,
        retriever=None,
        explain=True,  # no key in the test env, so it falls back to the evidence report
    )
    assert report["most_likely_file"] == "auth/session.py"
    assert report["most_likely_symbol"] == "validate_session_token"
    assert report["citations"]
    assert report["direct_evidence"]
    assert report["inferences"]
    assert report["assumptions"]

    # Guard against LLM inventing non-retrieved files in alternative_causes
    updated = apply_llm_narrative(
        report,
        {
            "root_cause": "Likely token verification failure.",
            "suggested_fix": "Verify SECRET_KEY.",
            "alternative_causes": [
                {"file_path": "nonexistent/fake.py", "symbol_path": "fake_fn", "summary": "Hallucinated"},
                {"file_path": "api/middleware.py", "symbol_path": "auth_required", "summary": "Caller check"},
            ],
        },
        {report["direct_evidence"][0]["file_path"]},
    )
    alt_files = [a["file_path"] for a in updated["alternative_causes"]]
    assert "nonexistent/fake.py" not in alt_files
    assert "api/middleware.py" in alt_files


def test_explanation_uses_gemini_key_from_environment(monkeypatch):
    from src.synthesis.llm import DEFAULT_GEMINI_MODEL, explanation_available, gemini_model

    # An empty value (not delenv) keeps load_dotenv() from refilling it from .env.
    monkeypatch.setenv("GOOGLE_API_KEY", "")
    assert explanation_available() is False

    monkeypatch.setenv("GOOGLE_API_KEY", "test-gemini-key")
    assert explanation_available() is True

    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.0-flash")
    assert gemini_model() == "gemini-2.0-flash"
    monkeypatch.setenv("GEMINI_MODEL", "gpt-4o")
    assert gemini_model() == DEFAULT_GEMINI_MODEL


def test_prose_words_are_not_treated_as_function_names():
    parsed = parse_bug(BugInput(
        title="Cart total is wrong",
        description="The invoice discount is applied twice; see apply_discount and cartTotal.",
    ))
    assert "apply_discount" in parsed.functions
    assert "cartTotal" in parsed.functions
    assert "invoice" not in parsed.functions
    assert "discount" not in parsed.functions


def test_generated_sample_points_at_real_code():
    from src.services.samples import generated_sample

    chunks = _sample_chunks()
    sample = generated_sample(chunks)
    assert sample is not None
    assert sample["source"] == "generated"
    assert any(chunk.file_path in sample["stack_trace"] for chunk in chunks)
