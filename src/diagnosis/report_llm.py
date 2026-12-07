"""Ask Gemini to explain a ranked bug report (explainable-AI narrative).

The model receives only retrieved snippets. Callers keep the ranker's file,
symbol, line numbers, and scores even if the model disagrees.
"""

from __future__ import annotations

import json
import re

from src.synthesis.llm import explanation_available, generate_text

SYSTEM = """You explain a software bug using only the retrieved code you are given.
Return a single JSON object and no markdown fence.
Distinguish what the code shows from what you infer.
Do not invent file names, functions, or line numbers.
If the evidence is weak, say so in "uncertainty".
The probable location has already been chosen by a ranker. Explain that location.
Do not claim the root cause is confirmed.
"""


def synthesize_bug_narrative(fields: dict) -> dict:
    if not explanation_available():
        raise RuntimeError("Gemini is not configured")

    evidence = []
    for item in fields.get("direct_evidence") or []:
        evidence.append(
            f"[{item['file_path']}:{item['start_line']}-{item['end_line']}] {item.get('symbol_path')}\n"
            f"```\n{item.get('snippet')}\n```"
        )
    payload = {
        "bug_summary_hint": fields.get("bug_summary"),
        "error_interpretation_hint": fields.get("error_interpretation"),
        "ranked_location": {
            "file": fields.get("most_likely_file"),
            "symbol": fields.get("most_likely_symbol_path"),
            "lines": [fields.get("start_line"), fields.get("end_line")],
            "score": fields.get("ranking_score"),
            "confidence_basis": fields.get("confidence_basis"),
        },
        "alternatives": fields.get("alternative_causes"),
        "enriched_query": fields.get("enriched_query"),
        "evidence": evidence,
    }
    user = f"""Write a root-cause explanation from this JSON evidence.

{json.dumps(payload, indent=2)}

Return JSON with these string or list fields:
bug_summary, error_interpretation, root_cause, reasoning, inferences, assumptions,
alternative_causes (list of objects with summary, file_path, symbol_path),
suggested_fix, suggested_tests, uncertainty.
suggested_fix must be phrased as a suggestion, not a verified patch.
alternative_causes may only cite files present in the evidence.
"""
    text = generate_text(system=SYSTEM, prompt=user, json_output=True)
    return _parse_json(text)


def _parse_json(text: str) -> dict:
    text = text.strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if not match:
            raise ValueError("The model did not return JSON")
        data = json.loads(match.group(0))
    if not isinstance(data, dict):
        raise ValueError("The model returned JSON that is not an object")
    return data
