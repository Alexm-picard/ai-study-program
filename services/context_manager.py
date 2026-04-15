"""
Conversation context window management.

Prevents token overflow when passing chat history to LLMs with limited
context windows (e.g. Llama 3.1 8B has ~8K tokens).  Implements a
sliding-window strategy that always preserves the system prompt and
the most recent messages.
"""

import logging
from typing import List, Dict

logger = logging.getLogger(__name__)

# Conservative word-to-token ratio for estimation without a tokenizer dep.
# Most English text averages ~1.3 tokens/word; we use 1.5 for safety.
_WORDS_PER_TOKEN = 1 / 1.5


def estimate_tokens(text: str) -> int:
    """Estimate token count from word count (no tokenizer dependency)."""
    return max(1, int(len(text.split()) / _WORDS_PER_TOKEN))


def trim_conversation_history(
    messages: List[Dict[str, str]],
    max_tokens: int = 6000,
    preserve_last: int = 4,
) -> List[Dict[str, str]]:
    """Trim conversation history to fit within a token budget.

    Strategy: always keep the *first* message (system context / first user
    question) and the *last N* messages (most recent context).  Drop
    middle messages oldest-first until the total estimate fits.

    Args:
        messages: List of ``{"role": ..., "content": ...}`` dicts.
        max_tokens: Maximum token budget for the conversation history.
        preserve_last: Number of most-recent messages to always keep.

    Returns:
        Trimmed list of messages that fits within the token budget.
    """
    if not messages:
        return []

    # Fast path: everything fits
    total = sum(estimate_tokens(m["content"]) for m in messages)
    if total <= max_tokens:
        return messages

    # Always keep first message + last N messages
    if len(messages) <= preserve_last + 1:
        # Can't trim further structurally — return as-is and let the LLM
        # handle truncation (better than returning nothing).
        return messages

    first = messages[:1]
    tail = messages[-preserve_last:]
    middle = messages[1:-preserve_last]

    # Start with guaranteed tokens
    budget_used = sum(estimate_tokens(m["content"]) for m in first + tail)

    if budget_used >= max_tokens:
        # Even first + tail exceed budget — just return tail
        logger.warning(
            "Context window: even %d preserved messages exceed %d token budget",
            preserve_last + 1,
            max_tokens,
        )
        return tail

    # Fill middle from most-recent to oldest (keep recency)
    kept_middle: List[Dict[str, str]] = []
    for msg in reversed(middle):
        msg_tokens = estimate_tokens(msg["content"])
        if budget_used + msg_tokens <= max_tokens:
            kept_middle.insert(0, msg)
            budget_used += msg_tokens
        else:
            break  # Remaining older messages won't fit

    trimmed_count = len(middle) - len(kept_middle)
    if trimmed_count > 0:
        logger.info(
            "Context window: trimmed %d/%d middle messages to fit %d token budget",
            trimmed_count,
            len(messages),
            max_tokens,
        )

    return first + kept_middle + tail
