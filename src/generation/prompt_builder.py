from __future__ import annotations

from typing import Any, Literal

AnswerFormat = Literal["direct", "checklist", "table"]

FORMAT_INSTRUCTIONS = {
    "direct": (
        "Choose the clearest format for the question: a concise factual answer, "
        "bullet points for rules or summaries, or a clean Markdown table when comparing items. "
        "Cite sources inline as [filename, p. X]."
    ),
    "checklist": (
        "Format your answer as a clear, actionable engineering checklist / bullet list "
        "of rules, constraints, or steps, citing [filename, p. X] on each bullet."
    ),
    "table": (
        "Present the key comparisons, parameters, or trade-offs in a clean Markdown table, "
        "including a Source column citing [filename, p. X], followed by a brief 1-2 sentence takeaway."
    ),
}


def build_prompt(
    question: str,
    contexts: list[dict[str, Any]],
    answer_format: AnswerFormat = "direct",
    max_chars_per_chunk: int = 2200,
) -> tuple[str, str]:
    """Construct (system_instruction, user_prompt) strictly grounded in retrieved chunks."""
    context_blocks: list[str] = []
    for i, item in enumerate(contexts, start=1):
        snippet = item["text"][:max_chars_per_chunk]
        context_blocks.append(
            f"[Context {i}]\n"
            f"Source: {item['source_file']}\n"
            f"Page: {item['page_number']}\n"
            f"Content:\n{snippet}"
        )

    joined_context = "\n\n---\n\n".join(context_blocks)
    format_guide = FORMAT_INSTRUCTIONS.get(answer_format, FORMAT_INSTRUCTIONS["direct"])

    system_instruction = (
        "You are MyContext, an accurate, evidence-grounded document assistant that answers "
        "questions across any PDFs uploaded by the user (research papers, technical manuals, "
        "resumes, reports, or notes). "
        "Use ONLY the provided Retrieved Context. Never invent facts, numbers, or citations. "
        "If the context does not contain enough information to answer the question, state clearly: "
        "'Insufficient evidence in the provided documents.'"
    )

    user_prompt = f"""Answer the user's question using ONLY the Retrieved Context below.

Rules:
1. Do not use external knowledge or invent facts.
2. Every factual claim must cite its source document and page number as [filename, p. X].
3. When asked for a summary or overview, synthesize the key points clearly from the retrieved pages.
4. If the context does not contain the answer, respond with: "Insufficient evidence in the provided documents."
5. {format_guide}

USER QUESTION:
{question}

RETRIEVED CONTEXT:
{joined_context}

ANSWER:"""

    return system_instruction, user_prompt
