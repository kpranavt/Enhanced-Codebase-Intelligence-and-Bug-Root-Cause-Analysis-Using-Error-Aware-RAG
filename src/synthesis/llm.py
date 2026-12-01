"""
Synthesis: turn retrieved chunks + the user's question into a grounded answer.

Uses the Anthropic API (Claude) by default. The prompt requires the model to
cite file:line for every claim and to distinguish "what the code does" from
"my inference about intent" — see Section 7 of the spec.
"""

from __future__ import annotations

import os

SYSTEM_PROMPT = """You are a senior engineer explaining a codebase to a teammate.
You will be given the developer's question and a set of retrieved code chunks,
each labeled with its file path and line range.

Rules:
- Ground every factual claim in the provided chunks. Cite the file and line
  range for each claim, like: (src/auth/session.py:22-28)
- If you are inferring intent rather than describing what the code literally
  does, say so explicitly ("This appears to be intended for...").
- If the retrieved chunks are insufficient to answer confidently, say so
  instead of guessing.
- When explaining a flow across multiple functions, present it in call order
  if that information is available, not in retrieval-score order.
- Be concise. Prefer a short explanation plus the key code reference over a
  long essay.
"""


def _format_chunks_for_prompt(chunks: list[dict]) -> str:
    blocks = []
    for c in chunks:
        meta = c["metadata"]
        header = f"[{meta['file_path']}:{meta['start_line']}-{meta['end_line']}] {meta.get('symbol_path', '')}"
        doc = f"\n# {meta['docstring']}" if meta.get("docstring") else ""
        blocks.append(f"{header}{doc}\n```{meta.get('language', '')}\n{c['code']}\n```")
    return "\n\n".join(blocks)


def resolve_llm_provider(provider: str = "", model: str = "") -> str | None:
    """Return 'anthropic' or 'openai' if configured with an API key, else None."""
    has_anthropic = bool(os.getenv("ANTHROPIC_API_KEY"))
    has_openai = bool(os.getenv("OPENAI_API_KEY"))
    explicit = (provider or os.getenv("LLM_PROVIDER", "")).strip().lower()
    if explicit == "anthropic":
        return "anthropic" if has_anthropic else None
    if explicit == "openai":
        return "openai" if has_openai else None

    lowered_model = (model or "").strip().lower()
    if lowered_model.startswith(("gpt-", "o1", "o3", "o4")) and has_openai:
        return "openai"
    if has_anthropic:
        return "anthropic"
    if has_openai:
        return "openai"
    return None


def llm_available(provider: str = "", model: str = "") -> bool:
    return resolve_llm_provider(provider=provider, model=model) is not None


def _default_model_for(provider: str, requested_model: str) -> str:
    if provider == "openai" and (not requested_model or requested_model.startswith("claude-")):
        return os.getenv("OPENAI_LLM_MODEL", "gpt-4o-mini")
    if provider == "anthropic" and (not requested_model or requested_model.startswith(("gpt-", "o1", "o3", "o4"))):
        return os.getenv("ANTHROPIC_LLM_MODEL", "claude-sonnet-4-6")
    return requested_model


def synthesize_answer(
    question: str,
    retrieved_chunks: list[dict],
    model: str = "claude-sonnet-4-6",
    temperature: float = 0.2,
    max_tokens: int = 1024,
    provider: str = "",
) -> str:
    active_provider = resolve_llm_provider(provider=provider, model=model)
    if active_provider is None:
        raise RuntimeError("No LLM API key is configured (set ANTHROPIC_API_KEY or OPENAI_API_KEY).")

    selected_model = _default_model_for(active_provider, model)
    context_block = _format_chunks_for_prompt(retrieved_chunks)

    user_message = f"""Question: {question}

Retrieved code chunks:

{context_block}

Answer the question using only the chunks above."""

    if active_provider == "openai":
        from openai import OpenAI

        client = OpenAI()
        response = client.chat.completions.create(
            model=selected_model,
            temperature=temperature,
            max_tokens=max_tokens,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
        )
        return response.choices[0].message.content or ""

    import anthropic

    client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from env
    response = client.messages.create(
        model=selected_model,
        max_tokens=max_tokens,
        temperature=temperature,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_message}],
    )
    return "".join(block.text for block in response.content if hasattr(block, "text"))
