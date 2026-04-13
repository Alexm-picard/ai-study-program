"""Extra tests for services/llm_service.py — generate_quiz_questions, _parse_quiz_questions, generate_title."""

import pytest
from unittest.mock import AsyncMock, patch


# ---------------------------------------------------------------------------
# Fixture: a pre-built LLMService instance with mocked credentials
# ---------------------------------------------------------------------------


@pytest.fixture()
def llm_service():
    """Return an LLMService with patched settings (no real Cloudflare creds needed)."""
    with patch("services.llm_service.settings") as mock_settings:
        mock_settings.cloudflare_account_id = "test-account"
        mock_settings.cloudflare_api_token = "test-token"
        from services.llm_service import LLMService

        svc = LLMService()
    return svc


# ---------------------------------------------------------------------------
# generate_quiz_questions — success
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_generate_quiz_questions_success(llm_service):
    """Returns a list of parsed question dicts on a successful LLM call."""
    raw_response = (
        "TYPE: multiple_choice\n"
        "Q: What is 2+2?\n"
        "OPTIONS: <A> 3 | <B> 4 | <C> 5 | <D> 6\n"
        "ANSWER: 4\n"
        "---\n"
        "TYPE: short_answer\n"
        "Q: Name the capital of France.\n"
        "ANSWER: Paris\n"
        "---"
    )
    llm_service.generate_response = AsyncMock(return_value=raw_response)

    questions = await llm_service.generate_quiz_questions("Some context text", count=2)

    assert len(questions) == 2
    assert questions[0]["type"] == "multiple_choice"
    assert questions[0]["question"] == "What is 2+2?"
    assert questions[0]["answer"] == "4"
    assert "options" in questions[0]
    assert questions[1]["type"] == "short_answer"
    assert questions[1]["answer"] == "Paris"


@pytest.mark.asyncio
async def test_generate_quiz_questions_returns_empty_on_exception(llm_service):
    """Returns an empty list when generate_response raises an exception."""
    llm_service.generate_response = AsyncMock(side_effect=RuntimeError("LLM down"))

    questions = await llm_service.generate_quiz_questions("context")
    assert questions == []


@pytest.mark.asyncio
async def test_generate_quiz_questions_truncates_context(llm_service):
    """Context is capped at 2000 chars before being sent to the LLM."""
    captured_prompt = {}

    async def _capture(prompt, system_prompt):
        captured_prompt["prompt"] = prompt
        return "TYPE: short_answer\nQ: Q?\nANSWER: A\n---"

    llm_service.generate_response = _capture

    long_context = "x" * 5000
    await llm_service.generate_quiz_questions(long_context)

    # The context embedded in the prompt should be capped at 2000 chars
    assert "x" * 2001 not in captured_prompt["prompt"]


# ---------------------------------------------------------------------------
# _parse_quiz_questions
# ---------------------------------------------------------------------------


def test_parse_quiz_questions_multiple_choice(llm_service):
    """Parses a well-formed multiple-choice block."""
    raw = (
        "TYPE: multiple_choice\n"
        "Q: Which planet is closest to the Sun?\n"
        "OPTIONS: <A> Venus | <B> Mercury | <C> Mars | <D> Earth\n"
        "ANSWER: Mercury\n"
        "---"
    )
    from services.llm_service import LLMService

    questions = LLMService._parse_quiz_questions(raw)
    assert len(questions) == 1
    q = questions[0]
    assert q["type"] == "multiple_choice"
    assert "Mercury" in q["question"] or "Sun" in q["question"]
    assert q["answer"] == "Mercury"
    assert "options" in q
    assert len(q["options"]) == 4


def test_parse_quiz_questions_short_answer(llm_service):
    """Parses a short-answer block without OPTIONS."""
    raw = "TYPE: short_answer\nQ: What is H2O?\nANSWER: Water\n---"
    from services.llm_service import LLMService

    questions = LLMService._parse_quiz_questions(raw)
    assert len(questions) == 1
    assert questions[0]["type"] == "short_answer"
    assert "options" not in questions[0]


def test_parse_quiz_questions_missing_answer_skipped():
    """Blocks without ANSWER: are skipped."""
    raw = "TYPE: short_answer\nQ: What is X?\n---"
    from services.llm_service import LLMService

    questions = LLMService._parse_quiz_questions(raw)
    assert questions == []


def test_parse_quiz_questions_missing_question_skipped():
    """Blocks without Q: are skipped."""
    raw = "TYPE: short_answer\nANSWER: Something\n---"
    from services.llm_service import LLMService

    questions = LLMService._parse_quiz_questions(raw)
    assert questions == []


def test_parse_quiz_questions_empty_input():
    """Empty string returns an empty list without raising."""
    from services.llm_service import LLMService

    assert LLMService._parse_quiz_questions("") == []


def test_parse_quiz_questions_defaults_to_short_answer_when_type_missing():
    """Blocks without TYPE: default to 'short_answer'."""
    raw = "Q: What is gravity?\nANSWER: A force\n---"
    from services.llm_service import LLMService

    questions = LLMService._parse_quiz_questions(raw)
    assert len(questions) == 1
    assert questions[0]["type"] == "short_answer"


def test_parse_quiz_questions_multiple_blocks():
    """Multiple ---separated blocks are all parsed."""
    raw = (
        "TYPE: short_answer\nQ: Q1?\nANSWER: A1\n"
        "---\n"
        "TYPE: short_answer\nQ: Q2?\nANSWER: A2\n"
        "---\n"
        "TYPE: short_answer\nQ: Q3?\nANSWER: A3\n"
        "---"
    )
    from services.llm_service import LLMService

    questions = LLMService._parse_quiz_questions(raw)
    assert len(questions) == 3


# ---------------------------------------------------------------------------
# generate_title — success
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_generate_title_success(llm_service):
    """Returns a clean title string on success."""
    llm_service.generate_response = AsyncMock(return_value="  Introduction to Machine Learning  ")

    title = await llm_service.generate_title("What is machine learning?")
    assert title == "Introduction to Machine Learning"


@pytest.mark.asyncio
async def test_generate_title_strips_quotes(llm_service):
    """Surrounding quotes are stripped from the title."""
    llm_service.generate_response = AsyncMock(return_value='"Deep Learning Basics"')

    title = await llm_service.generate_title("Tell me about deep learning")
    assert title == "Deep Learning Basics"


@pytest.mark.asyncio
async def test_generate_title_caps_at_80_chars(llm_service):
    """Title is capped at 80 characters."""
    llm_service.generate_response = AsyncMock(return_value="W" * 200)

    title = await llm_service.generate_title("some question")
    assert len(title) == 80


@pytest.mark.asyncio
async def test_generate_title_falls_back_on_empty_response(llm_service):
    """Falls back to first 50 chars of the message when LLM returns empty string."""
    llm_service.generate_response = AsyncMock(return_value="   ")

    message = "What are the main differences between SQL and NoSQL databases?"
    title = await llm_service.generate_title(message)
    assert title == message[:50]


@pytest.mark.asyncio
async def test_generate_title_falls_back_on_exception(llm_service):
    """Falls back to first 50 chars of the message when generate_response raises."""
    llm_service.generate_response = AsyncMock(side_effect=RuntimeError("LLM timeout"))

    message = "Explain backpropagation in neural networks please."
    title = await llm_service.generate_title(message)
    assert title == message[:50]


# ---------------------------------------------------------------------------
# get_llm_service singleton
# ---------------------------------------------------------------------------


def test_get_llm_service_returns_singleton():
    """get_llm_service returns the same instance on repeated calls."""
    import services.llm_service as llm_mod

    llm_mod._llm_service = None

    with patch("services.llm_service.settings") as mock_settings:
        mock_settings.cloudflare_account_id = "acc"
        mock_settings.cloudflare_api_token = "tok"
        from services.llm_service import get_llm_service

        s1 = get_llm_service()
        s2 = get_llm_service()

    assert s1 is s2

    llm_mod._llm_service = None
