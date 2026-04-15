"""Tests for services/context_manager.py — conversation history trimming."""

from services.context_manager import estimate_tokens, trim_conversation_history


def _msg(role: str, word_count: int) -> dict:
    """Build a message with approximately `word_count` words."""
    return {"role": role, "content": " ".join(["word"] * word_count)}


# ---------------------------------------------------------------------------
# estimate_tokens
# ---------------------------------------------------------------------------


def test_estimate_tokens_empty_string():
    assert estimate_tokens("") == 1  # min clamp


def test_estimate_tokens_single_word():
    assert estimate_tokens("hello") >= 1


def test_estimate_tokens_scales_with_length():
    short = estimate_tokens("one two three")
    long = estimate_tokens("one two three four five six seven eight nine ten")
    assert long > short


# ---------------------------------------------------------------------------
# trim_conversation_history — fast path
# ---------------------------------------------------------------------------


def test_trim_returns_empty_for_empty_input():
    assert trim_conversation_history([]) == []


def test_trim_returns_all_when_under_budget():
    msgs = [_msg("user", 5), _msg("assistant", 5)]
    result = trim_conversation_history(msgs, max_tokens=10000)
    assert result == msgs


# ---------------------------------------------------------------------------
# trim_conversation_history — trimming behaviour
# ---------------------------------------------------------------------------


def test_trim_preserves_first_and_last_messages():
    """First message (context) and last N messages must always survive."""
    msgs = [_msg("user", 50)] + [_msg("assistant", 50) for _ in range(10)] + [_msg("user", 50)]
    result = trim_conversation_history(msgs, max_tokens=300, preserve_last=2)
    # First and last 2 should be present
    assert result[0] == msgs[0]
    assert result[-1] == msgs[-1]
    assert result[-2] == msgs[-2]
    assert len(result) < len(msgs)


def test_trim_drops_oldest_middle_messages_first():
    """When trimming, the most recent middle messages should be kept."""
    msgs = [
        {"role": "user", "content": "first"},
        {"role": "assistant", "content": "old middle " * 100},  # big
        {"role": "user", "content": "recent middle"},
        {"role": "assistant", "content": "second to last"},
        {"role": "user", "content": "last"},
    ]
    result = trim_conversation_history(msgs, max_tokens=50, preserve_last=2)
    contents = [m["content"] for m in result]
    assert "first" in contents
    assert "last" in contents
    assert "second to last" in contents


def test_trim_returns_tail_when_even_first_plus_tail_exceeds_budget():
    """Edge case: even the preserved messages exceed the budget."""
    msgs = [_msg("user", 500)] + [_msg("assistant", 500) for _ in range(8)]
    result = trim_conversation_history(msgs, max_tokens=10, preserve_last=2)
    # Should return just the tail since first + tail already over budget
    assert len(result) == 2


def test_trim_returns_all_when_few_messages():
    """If message count <= preserve_last + 1, return all (can't trim structurally)."""
    msgs = [_msg("user", 200), _msg("assistant", 200)]
    result = trim_conversation_history(msgs, max_tokens=10, preserve_last=4)
    assert result == msgs
