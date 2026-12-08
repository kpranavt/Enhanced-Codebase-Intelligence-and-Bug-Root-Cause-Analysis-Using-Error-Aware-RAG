"""Compare keyword baseline retrieval with the bug-ranking pipeline.

Metrics are computed from the bundled sample repository and the labeled cases
in evaluation/cases.json. Nothing is filled in ahead of a run.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from src.diagnosis.analyzer import analyze_bug
from src.diagnosis.models import BugInput
from src.ingestion.repo_loader import iter_source_files
from src.parsing.call_graph import build_call_graph
from src.parsing.chunker import chunk_file
from src.retrieval.symbol_index import SymbolIndex
from src.services.paths import PROJECT_ROOT, data_dir

CASES_PATH = PROJECT_ROOT / "evaluation" / "cases.json"
SAMPLE_REPO = PROJECT_ROOT / "examples" / "sample_repo"

METHODOLOGY = (
    "Both systems search the same AST chunks from examples/sample_repo. "
    "The baseline ranks chunks with BM25 over the bug title, description, error message, "
    "exception type, and expected/actual behavior text. It does not parse stack traces or expand the call graph. "
    "The proposed system parses the report, builds a short enriched query, matches stack "
    "files and symbols, and ranks with the configured signals. Semantic similarity is included "
    "only when include_semantic is true and the embedding backend loads. "
    "A hit is correct when the gold function name matches the chunk symbol, or when file-level "
    "metrics match a gold path suffix. Recall@k is 1 if any gold item appears in the top k. "
    "MRR uses the rank of the first gold function. Precision@k is the fraction of the top k "
    "chunks whose file is a gold file. Root-cause symbol correctness is 1 when the top proposed "
    "symbol is a gold function. Citation correctness is 1 when the top proposed file is a gold file."
)


def default_results_path() -> Path:
    return data_dir() / "evaluation_results.json"


def load_cases(path: Path | None = None) -> list[dict]:
    raw = json.loads((path or CASES_PATH).read_text(encoding="utf-8"))
    if not isinstance(raw, list) or not raw:
        raise ValueError("The evaluation case file is empty")
    return raw


def load_sample_chunks(repo_root: Path | None = None) -> list:
    root = repo_root or SAMPLE_REPO
    if not root.exists():
        raise FileNotFoundError(f"Sample repository not found at {root}")
    chunks = []
    for source in iter_source_files(root, root.name):
        text = source.absolute_path.read_text(encoding="utf-8", errors="replace")
        chunks.extend(chunk_file(root.name, source.file_path, text))
    build_call_graph(chunks)
    if not chunks:
        raise ValueError(f"No supported source files were found in {root}")
    return chunks


def run_evaluation(
    *,
    include_semantic: bool = False,
    cases_path: Path | None = None,
    repo_root: Path | None = None,
    results_path: Path | None = None,
    retriever=None,
) -> dict:
    cases = load_cases(cases_path)
    chunks = load_sample_chunks(repo_root)
    semantic_note = "Semantic similarity was not requested for this run."
    active_retriever = retriever
    if include_semantic and active_retriever is None:
        active_retriever, semantic_note = _try_semantic(chunks)

    per_case = []
    for case in cases:
        baseline = _baseline_hits(chunks, case)
        proposed = analyze_bug(_bug_input(case), chunks, retriever=active_retriever, explain=False, retrieval_note=semantic_note)
        per_case.append({
            "id": case["id"],
            "title": case.get("title") or case["id"],
            "gold_files": case["gold_files"],
            "gold_functions": case["gold_functions"],
            "baseline": _case_metrics(baseline, case),
            "proposed": _case_metrics(_proposed_hits(proposed), case),
        })

    result = {
        "status": "completed",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "repository": str(repo_root or SAMPLE_REPO),
        "case_count": len(per_case),
        "semantic_search_used": active_retriever is not None,
        "semantic_note": semantic_note,
        "methodology": METHODOLOGY,
        "cases": per_case,
        "baseline": _average(per_case, "baseline"),
        "proposed": _average(per_case, "proposed"),
    }
    if results_path is not None:
        results_path.parent.mkdir(parents=True, exist_ok=True)
        results_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def load_results(path: Path | None = None) -> dict | None:
    target = path or default_results_path()
    if not target.exists():
        return None
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(data, dict) or "baseline" not in data or "proposed" not in data:
        return None
    return data


def _try_semantic(chunks):
    try:
        from src.indexing.embeddings import get_embedding_backend
        from src.indexing.vector_store import VectorStore
        from src.retrieval.retriever import HybridRetriever
        import tempfile

        temporary = tempfile.mkdtemp(prefix="rag-eval-")
        embedder = get_embedding_backend()
        store = VectorStore(persist_dir=temporary, embedding_backend=embedder)
        store.upsert_chunks(chunks)
        return HybridRetriever(store, SymbolIndex(chunks)), "Semantic similarity used a temporary vector index of the sample repository."
    except Exception as exc:
        return None, f"Semantic similarity could not be loaded ({exc}). The run continued without it."


def _bug_input(case: dict) -> BugInput:
    return BugInput(
        title=case.get("title") or "",
        description=case.get("description") or "",
        error_message=case.get("error_message") or "",
        exception_type=case.get("exception_type") or "",
        stack_trace=case.get("stack_trace") or "",
        expected_behavior=case.get("expected_behavior") or "",
        actual_behavior=case.get("actual_behavior") or "",
        additional_context=case.get("additional_context") or "",
    )


def _baseline_hits(chunks, case: dict) -> list[dict]:
    text = " ".join(filter(None, [
        case.get("title"), case.get("description"), case.get("error_message"), case.get("exception_type"),
        case.get("expected_behavior"), case.get("actual_behavior"), case.get("additional_context"),
    ]))
    index = SymbolIndex(chunks)
    hits = index.search(text, n_results=10)
    return [
        {
            "file_path": hit["metadata"]["file_path"],
            "symbol_name": hit["metadata"]["symbol_name"],
            "score": hit.get("bm25_score"),
        }
        for hit in hits
    ]


def _proposed_hits(report: dict) -> list[dict]:
    hits = []
    for location in report.get("locations") or []:
        hits.append({
            "file_path": location["file_path"],
            "symbol_name": location["symbol_name"],
            "score": location.get("score"),
        })
    return hits


def _case_metrics(hits: list[dict], case: dict) -> dict:
    files = [hit["file_path"].replace("\\", "/") for hit in hits]
    functions = [hit["symbol_name"] for hit in hits]
    gold_files = case["gold_files"]
    gold_functions = [name.lower() for name in case["gold_functions"]]

    def file_hit(path: str) -> bool:
        return any(path.endswith(gold) or gold.endswith(path) for gold in gold_files)

    def recall(k: int, gold: list[str], found: list[str], predicate) -> float:
        window = found[:k]
        return 1.0 if any(predicate(item) for item in window) else 0.0

    function_rank = None
    for index, name in enumerate(functions, 1):
        if name.lower() in gold_functions:
            function_rank = index
            break
    precision_values = {}
    for k in (1, 5, 10):
        window = files[:k]
        if k == 0:
            precision_values[k] = 0.0
        else:
            precision_values[k] = (sum(1 for path in window if file_hit(path)) / k) if window else 0.0
    context_rel = (
        sum(1 for path, fn in zip(files[:5], functions[:5]) if file_hit(path) or fn.lower() in gold_functions)
        / len(files[:5])
    ) if files[:5] else 0.0
    top1_acc = (
        1.0
        if files and functions and file_hit(files[0]) and functions[0].lower() in gold_functions
        else 0.0
    )
    return {
        "top1_accuracy": top1_acc,
        "recall_at_1": recall(1, gold_functions, functions, lambda name: name.lower() in gold_functions),
        "recall_at_5": recall(5, gold_functions, functions, lambda name: name.lower() in gold_functions),
        "recall_at_10": recall(10, gold_functions, functions, lambda name: name.lower() in gold_functions),
        "mrr": 0.0 if function_rank is None else 1.0 / function_rank,
        "precision_at_1": precision_values[1],
        "precision_at_5": precision_values[5],
        "precision_at_10": precision_values[10],
        "file_recall_at_1": recall(1, gold_files, files, file_hit),
        "file_recall_at_5": recall(5, gold_files, files, file_hit),
        "citation_correct": 1.0 if files and file_hit(files[0]) else 0.0,
        "root_cause_symbol_correct": 1.0 if functions and functions[0].lower() in gold_functions else 0.0,
        "context_relevance": round(context_rel, 4),
        "top_file": files[0] if files else None,
        "top_function": functions[0] if functions else None,
    }


def _average(cases: list[dict], side: str) -> dict:
    keys = [
        "top1_accuracy", "recall_at_1", "recall_at_5", "recall_at_10", "mrr",
        "precision_at_1", "precision_at_5", "precision_at_10",
        "file_recall_at_1", "file_recall_at_5",
        "citation_correct", "root_cause_symbol_correct", "context_relevance",
    ]
    totals = {key: 0.0 for key in keys}
    for case in cases:
        for key in keys:
            totals[key] += float(case[side][key])
    count = len(cases) or 1
    return {key: round(value / count, 4) for key, value in totals.items()}
