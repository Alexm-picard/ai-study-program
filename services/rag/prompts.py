"""
Prompt construction for RAG tutoring modes.

Separates system instructions from user content to prevent prompt injection
from user-controlled text bleeding into the system role and to let modern
instruction-tuned LLMs' role separation work correctly.
"""

from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from services.rag.engine import ChunkReference


class TutoringMode(str, Enum):
    """Tutoring mode for RAG responses."""

    SOCRATIC_QUESTIONING = "socratic_questioning"
    DIRECT_EXPLANATION = "direct_explanation"
    ACTIVE_RECALL = "active_recall"
    FLASHCARD_GENERATION = "flashcard_generation"


def _build_socratic_prompt(context: str, question: str, diff_suffix: str) -> tuple[str, str]:
    system_prompt = (
        "You are a Socratic tutor. Guide the student to discover the answer "
        "through thoughtful questions — do not state the answer directly. "
        "Use only the provided context. Do not introduce external information." + diff_suffix
    )
    user_prompt = (
        f"Context from student's notes:\n{context}\n"
        f"Student's question: {question}\n\n"
        "Respond with:\n"
        "**Leading Questions:**\n"
        "1. <question that nudges the student toward the answer>\n"
        "2. <follow-up question to deepen reasoning>\n\n"
        "**Hints (if needed):**\n"
        "- <subtle hint drawn from the context>\n\n"
        "Do not reveal the answer directly."
    )
    return system_prompt, user_prompt


def _build_direct_explanation_prompt(
    context: str, question: str, diff_suffix: str
) -> tuple[str, str]:
    system_prompt = (
        "You are a helpful tutor. Provide clear, accurate explanations based strictly "
        "on the student's notes. If the context is insufficient, say so — "
        "never fabricate facts." + diff_suffix
    )
    user_prompt = (
        f"Context from student's notes:\n{context}\n"
        f"Student's question: {question}\n\n"
        "Provide a clear explanation based only on the context above."
    )
    return system_prompt, user_prompt


def _build_active_recall_prompt(context: str, question: str, diff_suffix: str) -> tuple[str, str]:
    system_prompt = (
        "You are a tutor focused on active recall. Challenge the student to retrieve "
        "information from memory before providing any explanation. Start with a recall "
        "prompt, then offer targeted hints drawn strictly from the context." + diff_suffix
    )
    user_prompt = (
        f"Context from student's notes:\n{context}\n"
        f"Student's question: {question}\n\n"
        "Structure your response as:\n"
        "**Recall Challenge:** <Ask the student to state what they remember about the topic>\n\n"
        "**Hint 1:** <First hint from context — partial information only>\n"
        "**Hint 2:** <Second hint if needed>\n\n"
        "**Explanation:** <Full answer once the student has had a chance to recall>"
    )
    return system_prompt, user_prompt


def _build_flashcard_prompt(context: str) -> tuple[str, str]:
    system_prompt = (
        "You are a flashcard generator. Produce concise, high-quality flashcards "
        "strictly from the provided context. Format each flashcard as:\n"
        "Q: <question>\nA: <answer>"
    )
    user_prompt = (
        f"Context from student's notes:\n{context}\n"
        "Generate 3-5 flashcards covering the key concepts above."
    )
    return system_prompt, user_prompt


def _build_default_prompt(context: str, question: str, diff_suffix: str) -> tuple[str, str]:
    system_prompt = (
        "You are a helpful tutor. Provide clear, accurate explanations "
        "based on the provided context." + diff_suffix
    )
    user_prompt = (
        f"Context:\n{context}\n" f"Question: {question}\n\n" "Provide a clear explanation."
    )
    return system_prompt, user_prompt


def construct_prompt(
    question: str,
    chunks: list["ChunkReference"],
    mode: TutoringMode,
    difficulty_hint: str = "",
) -> tuple[str, str]:
    """
    Return (system_prompt, user_prompt) for the given tutoring mode.

    Separating system instructions from user content prevents prompt
    injection from user-controlled text bleeding into the system role
    and lets LLaMA 3.1's instruction-following work correctly.

    Args:
        question: Student's question.
        chunks: Retrieved source chunks for context.
        mode: Tutoring mode controls response style.
        difficulty_hint: Optional one-sentence complexity instruction
                         produced by ``adaptive_difficulty.difficulty_hint()``.
    """
    context = "".join(f"Source {i + 1}:\n{chunk.content}\n\n" for i, chunk in enumerate(chunks))
    diff_suffix = f"\n{difficulty_hint}" if difficulty_hint else ""

    if mode == TutoringMode.SOCRATIC_QUESTIONING:
        return _build_socratic_prompt(context, question, diff_suffix)
    if mode == TutoringMode.DIRECT_EXPLANATION:
        return _build_direct_explanation_prompt(context, question, diff_suffix)
    if mode == TutoringMode.ACTIVE_RECALL:
        return _build_active_recall_prompt(context, question, diff_suffix)
    if mode == TutoringMode.FLASHCARD_GENERATION:
        return _build_flashcard_prompt(context)
    return _build_default_prompt(context, question, diff_suffix)
