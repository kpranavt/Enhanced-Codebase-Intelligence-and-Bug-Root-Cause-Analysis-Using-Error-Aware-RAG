"""Assemble a structured report from ranked evidence.

Narrative fields written here describe the ranking. They are labeled as
inference. Confirmed facts are limited to extracted report fields and
retrieved code.
"""

from __future__ import annotations

from src.diagnosis.models import BugInput, ParsedBug
from src.diagnosis.ranker import RankedLocation


def snippet(code: str, max_lines: int = 80) -> str:
    lines = code.splitlines()
    if len(lines) <= max_lines:
        return code
    return "\n".join(lines[:max_lines]) + "\n# … snippet truncated to stay within the context budget"


def confidence_for(ranked: list[RankedLocation]) -> tuple[float, str, str]:
    if not ranked:
        return 0.0, "none", "No candidate locations were retrieved from the index."
    top = ranked[0].score
    gap = top - ranked[1].score if len(ranked) > 1 else top
    value = max(0.0, min(top, 1.0))
    notes = [f"The top weighted score is {top:.3f}. Each signal is 0–1 and the weights sum to 1."]
    if len(ranked) > 1:
        notes.append(f"The gap to the next candidate is {gap:.3f}.")
        if gap < 0.08:
            value *= 0.65
            notes.append("The top two scores are close, so confidence is reduced.")
    if top < 0.25:
        notes.append("The absolute score is low, so the location is only weakly supported.")
    if value >= 0.72:
        label = "high"
    elif value >= 0.4:
        label = "medium"
    else:
        label = "low"
    return round(value, 3), label, " ".join(notes)


def build_report_fields(
    report: BugInput,
    parsed: ParsedBug,
    ranked: list[RankedLocation],
    related: list[dict],
    enriched_query: str,
    retrieval_note: str,
) -> dict:
    confidence, label, basis = confidence_for(ranked)
    assumptions = [
        "A high rank means the code is relevant to the report. It does not prove that the code is defective.",
        "Call relationships come from the existing name-based static call graph, which can confuse functions that share a name.",
    ]
    if not parsed.frames:
        assumptions.append("No stack frames were parsed, so traceback file and function matches were not available.")
    if parsed.stack_truncated:
        assumptions.append(
            f"The stack trace had {parsed.stack_frame_count} frames. Analysis kept {len(parsed.frames)} frames from the start and the raise site."
        )
    if "unavailable" in retrieval_note.lower() or "skipped" in retrieval_note.lower() or "empty" in retrieval_note.lower():
        assumptions.append(retrieval_note)

    if not ranked:
        return {
            "bug_summary": _summary(report, parsed) or "The bug report did not match any indexed code.",
            "error_interpretation": _interpretation(parsed),
            "most_likely_file": None,
            "most_likely_symbol": None,
            "most_likely_symbol_path": None,
            "most_likely_node_type": None,
            "start_line": None,
            "end_line": None,
            "ranking_score": None,
            "confidence": confidence,
            "confidence_label": label,
            "confidence_basis": basis,
            "root_cause": "There is not enough indexed evidence to name a root cause.",
            "root_cause_kind": "insufficient_evidence",
            "reasoning": ["The retriever returned no candidate chunks for the enriched query or the extracted symbols."],
            "direct_evidence": [],
            "inferences": [],
            "assumptions": assumptions,
            "alternative_causes": [],
            "suggested_fix": "No fix is suggested because no repository evidence was retrieved.",
            "suggested_fix_kind": "unavailable",
            "suggested_tests": [],
            "related_functions": [],
            "related_files": [],
            "uncertainty": "Index the repository and include an error message, exception type, or stack trace.",
            "enriched_query": enriched_query,
            "retrieval_note": retrieval_note,
            "locations": [],
            "citations": [],
            "parsed": _parsed_dict(parsed),
        }

    top = ranked[0]
    alternatives = []
    for item in ranked[1:4]:
        alternatives.append({
            "file_path": item.file_path,
            "symbol_path": item.symbol_path,
            "start_line": item.start_line,
            "end_line": item.end_line,
            "score": item.score,
            "summary": item.reasons[0] if item.reasons else "Lower-ranked retrieved location.",
        })

    related_functions = []
    related_files = []
    for item in related:
        meta = item["metadata"]
        symbol = meta.get("symbol_path") or meta.get("symbol_name")
        if symbol and symbol not in related_functions:
            related_functions.append(symbol)
        file_path = meta.get("file_path")
        if file_path and file_path not in related_files and file_path != top.file_path:
            related_files.append(file_path)

    for item in ranked[1:6]:
        if item.file_path != top.file_path and item.file_path not in related_files:
            related_files.append(item.file_path)

    reasoning = list(top.reasons)
    reasoning.append(
        f"Score {top.score:.3f} is the weighted sum of semantic, keyword, stack, symbol, file, and dependency signals."
    )
    inferences = [
        f"The ranking places {top.symbol_path} in {top.file_path}:{top.start_line}-{top.end_line} first. That placement is an inference from the signals above."
    ]
    if parsed.exception_type:
        inferences.append(
            f"The submitted exception {parsed.exception_type} was used as a retrieval signal. The code was not executed to confirm it is raised there."
        )

    symbol_label = top.symbol_path or top.symbol_name or "the top-ranked chunk"
    suggested_tests = [
        f"Add a regression test that reproduces the reported behavior around {symbol_label}.",
        "Assert the exception type and the inputs described in the bug report, using the cited file and line range as the starting point.",
    ]
    if parsed.exception_type:
        suggested_tests.append(f"The test should fail with {parsed.exception_type} before a fix and pass after it.")

    return {
        "bug_summary": _summary(report, parsed),
        "error_interpretation": _interpretation(parsed),
        "most_likely_file": top.file_path,
        "most_likely_symbol": top.symbol_name,
        "most_likely_symbol_path": top.symbol_path,
        "most_likely_node_type": top.node_type,
        "start_line": top.start_line,
        "end_line": top.end_line,
        "ranking_score": top.score,
        "confidence": confidence,
        "confidence_label": label,
        "confidence_basis": basis,
        "root_cause": (
            f"The strongest evidence points at {top.symbol_path} in {top.file_path}:{top.start_line}-{top.end_line}. "
            "This is a probable location based on retrieval signals, not a confirmed defect."
        ),
        "root_cause_kind": "inference",
        "reasoning": reasoning,
        "direct_evidence": [_evidence(item, "direct") for item in ranked[:5]],
        "inferences": inferences,
        "assumptions": assumptions,
        "alternative_causes": alternatives,
        "suggested_fix": (
            "A line-level patch was not generated because no language model is configured. "
            f"Inspect {top.file_path}:{top.start_line}-{top.end_line} ({top.symbol_path}) before changing code."
        ),
        "suggested_fix_kind": "unavailable",
        "suggested_tests": suggested_tests,
        "related_functions": related_functions[:12],
        "related_files": related_files[:12],
        "uncertainty": basis,
        "enriched_query": enriched_query,
        "retrieval_note": retrieval_note,
        "locations": [_location(item) for item in ranked[:8]],
        "parsed": _parsed_dict(parsed),
    }


def apply_llm_narrative(fields: dict, narrative: dict, evidence_ids: set[str]) -> dict:
    """Merge model prose into the report. Location and scores stay with the ranker."""
    updated = dict(fields)
    for key in ("bug_summary", "error_interpretation", "root_cause", "uncertainty", "suggested_fix"):
        text = narrative.get(key)
        if isinstance(text, str) and text.strip():
            updated[key] = text.strip()
    if isinstance(narrative.get("reasoning"), list):
        updated["reasoning"] = [str(item) for item in narrative["reasoning"] if str(item).strip()] or updated["reasoning"]
    if isinstance(narrative.get("inferences"), list) and narrative["inferences"]:
        updated["inferences"] = [str(item) for item in narrative["inferences"] if str(item).strip()]
    if isinstance(narrative.get("assumptions"), list):
        extra = [str(item) for item in narrative["assumptions"] if str(item).strip()]
        updated["assumptions"] = list(dict.fromkeys(updated["assumptions"] + extra))
    if isinstance(narrative.get("suggested_tests"), list) and narrative["suggested_tests"]:
        updated["suggested_tests"] = [str(item) for item in narrative["suggested_tests"] if str(item).strip()]
    if updated.get("suggested_fix"):
        updated["suggested_fix_kind"] = "suggestion"
    # Drop alternative causes whose files were not retrieved.
    allowed_files = {item["file_path"] for item in fields.get("locations", [])}
    allowed_files.update(item["file_path"] for item in fields.get("direct_evidence", []))
    model_alts = narrative.get("alternative_causes")
    if isinstance(model_alts, list):
        kept = []
        removed = 0
        for alt in model_alts:
            if not isinstance(alt, dict):
                continue
            file_path = alt.get("file_path") or ""
            if file_path and file_path not in allowed_files:
                removed += 1
                continue
            kept.append({
                "file_path": file_path or None,
                "symbol_path": alt.get("symbol_path"),
                "summary": alt.get("summary") or "",
                "score": None,
            })
        if kept:
            updated["alternative_causes"] = kept
        if removed:
            updated["assumptions"].append(
                f"Removed {removed} model-written alternative cause(s) because the file was not in the retrieved set."
            )
    updated["llm_grounding"] = {
        "location_source": "ranker",
        "evidence_chunk_ids": sorted(evidence_ids),
    }
    return updated


def _summary(report: BugInput, parsed: ParsedBug) -> str:
    if report.title and report.description:
        return f"{report.title.strip()}: {' '.join(report.description.split())[:320]}"
    if report.title:
        return report.title.strip()
    if report.description:
        return " ".join(report.description.split())[:400]
    if parsed.exception_type and parsed.error_message:
        return f"{parsed.exception_type}: {parsed.error_message}"
    if parsed.exception_type:
        return f"Report centered on {parsed.exception_type}."
    return "Bug report submitted without a title or description."


def _interpretation(parsed: ParsedBug) -> str:
    if not parsed.exception_type and not parsed.error_message and not parsed.frames:
        return "No exception type, error message, or stack frame could be extracted. Retrieval has to rely on the description."
    bits = []
    if parsed.exception_type:
        bits.append(f"Exception type: {parsed.exception_type}.")
    if parsed.error_message:
        bits.append(f"Message: {parsed.error_message}.")
    if parsed.frames:
        bits.append(f"Parsed {parsed.stack_frame_count} stack frame(s).")
    if parsed.functions:
        bits.append("Functions: " + ", ".join(parsed.functions[:8]) + ".")
    if parsed.files:
        bits.append("Files: " + ", ".join(parsed.files[:8]) + ".")
    return " ".join(bits)


def _parsed_dict(parsed: ParsedBug) -> dict:
    return {
        "exception_type": parsed.exception_type,
        "error_message": parsed.error_message,
        "functions": parsed.functions,
        "classes": parsed.classes,
        "files": parsed.files,
        "keywords": parsed.keywords,
        "modules": parsed.modules,
        "stack_truncated": parsed.stack_truncated,
        "stack_frame_count": parsed.stack_frame_count,
        "frames": [
            {"file_path": frame.file_path, "line": frame.line, "function": frame.function}
            for frame in parsed.frames
        ],
    }


def _location(item: RankedLocation) -> dict:
    return {
        "file_path": item.file_path,
        "symbol_name": item.symbol_name,
        "symbol_path": item.symbol_path,
        "node_type": item.node_type,
        "start_line": item.start_line,
        "end_line": item.end_line,
        "score": item.score,
        "signals": item.signals,
        "contributions": item.contributions,
        "reasons": item.reasons,
    }


def _evidence(item: RankedLocation, role: str) -> dict:
    return {
        "role": role,
        "file_path": item.file_path,
        "symbol_name": item.symbol_name,
        "symbol_path": item.symbol_path,
        "start_line": item.start_line,
        "end_line": item.end_line,
        "snippet": snippet(item.code),
        "reasons": item.reasons,
        "score": item.score,
    }


def build_citations(fields: dict) -> list[dict]:
    """Unified evidence citations derived strictly from retrieved chunks."""
    citations: list[dict] = []
    seen: set[tuple] = set()
    for item in (fields.get("direct_evidence") or []) + (fields.get("related_evidence") or []):
        key = (item.get("file_path"), item.get("start_line"), item.get("end_line"))
        if key in seen:
            continue
        seen.add(key)
        citations.append({
            "role": item.get("role") or "direct",
            "relation": item.get("relation"),
            "file_path": item.get("file_path"),
            "symbol_name": item.get("symbol_name"),
            "symbol_path": item.get("symbol_path"),
            "start_line": item.get("start_line"),
            "end_line": item.get("end_line"),
            "snippet": item.get("snippet"),
        })
    return citations
