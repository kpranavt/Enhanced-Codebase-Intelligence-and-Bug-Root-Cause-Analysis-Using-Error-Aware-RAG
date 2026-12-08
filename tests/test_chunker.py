"""
Unit tests for the structural chunker. Run with: pytest tests/
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.parsing.call_graph import build_call_graph
from src.parsing.chunker import chunk_file

PYTHON_SAMPLE = '''
import os

class Widget:
    """A simple widget."""

    def __init__(self, name):
        self.name = name

    def render(self):
        """Render the widget to a string."""
        return f"<widget>{self.name}</widget>"


def make_default_widget():
    """Factory for a default widget."""
    w = Widget("default")
    return w.render()
'''


def test_chunk_boundaries_match_ast_nodes():
    chunks = chunk_file("test-repo", "widget.py", PYTHON_SAMPLE)
    symbol_paths = {c.symbol_path for c in chunks}
    assert "Widget" in symbol_paths
    assert "Widget.__init__" in symbol_paths
    assert "Widget.render" in symbol_paths
    assert "make_default_widget" in symbol_paths


def test_no_chunk_splits_a_function_body():
    chunks = chunk_file("test-repo", "widget.py", PYTHON_SAMPLE)
    render_chunk = next(c for c in chunks if c.symbol_path == "Widget.render")
    assert "def render" in render_chunk.code
    assert "return f\"<widget>" in render_chunk.code


def test_docstrings_are_extracted():
    chunks = chunk_file("test-repo", "widget.py", PYTHON_SAMPLE)
    class_chunk = next(c for c in chunks if c.symbol_path == "Widget")
    assert class_chunk.docstring == "A simple widget."
    init_chunk = next(c for c in chunks if c.symbol_path == "Widget.__init__")
    assert init_chunk.docstring is None  # no docstring on __init__, must not be misdetected


def test_unsupported_language_returns_empty():
    chunks = chunk_file("test-repo", "notes.txt", "just some text")
    assert chunks == []


def test_call_graph_links_caller_and_callee():
    chunks = chunk_file("test-repo", "widget.py", PYTHON_SAMPLE)
    build_call_graph(chunks)
    factory = next(c for c in chunks if c.symbol_path == "make_default_widget")
    render = next(c for c in chunks if c.symbol_path == "Widget.render")
    assert "Widget.render" in factory.calls
    assert "make_default_widget" in render.called_by


def test_multilanguage_ast_chunking():
    js_code = "function greetUser(name) {\n  return `hi ${name}`;\n}\n"
    ts_code = "interface Session {\n  userId: string;\n}\nfunction check(s: Session): boolean { return true; }\n"
    go_code = "package main\nfunc HandleAuth() bool {\n  return true\n}\n"
    java_code = "public class AuthService {\n  public boolean verify() { return true; }\n}\n"

    assert any(c.symbol_name == "greetUser" for c in chunk_file("r", "a.js", js_code))
    assert any(c.symbol_name == "Session" for c in chunk_file("r", "a.ts", ts_code))
    assert any(c.symbol_name == "HandleAuth" for c in chunk_file("r", "a.go", go_code))
    assert any(c.symbol_name == "AuthService" for c in chunk_file("r", "AuthService.java", java_code))


if __name__ == "__main__":
    test_chunk_boundaries_match_ast_nodes()
    test_no_chunk_splits_a_function_body()
    test_docstrings_are_extracted()
    test_unsupported_language_returns_empty()
    test_call_graph_links_caller_and_callee()
    print("All tests passed.")


def test_minified_and_vendored_files_are_skipped(tmp_path):
    from src.ingestion.repo_loader import iter_source_files

    (tmp_path / "app.py").write_text("def main():\n    return 1\n")
    (tmp_path / "lib").mkdir()
    (tmp_path / "lib" / "widget.min.js").write_text("function a(){return 1}")
    (tmp_path / "bundle.js").write_text("var x=1;" * 2000)
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "dep.js").write_text("function dep() {}\n")
    found = {f.file_path for f in iter_source_files(tmp_path, "repo")}
    assert found == {"app.py"}
