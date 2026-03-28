"""
Tests for services/llm_service.py — LLMService static/pure methods plus
the generate_response / generate_flashcards / generate_title / stream_response
methods (with httpx mocked).
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from services.llm_service import LLMService, get_llm_service


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def llm():
    """Return a real LLMService instance (credentials already set by conftest env vars)."""
    # Reset singleton so each test can use a fresh instance
    import services.llm_service as llm_mod

    original = llm_mod._llm_service_instance
    llm_mod._llm_service_instance = None
    svc = LLMService()
    yield svc
    llm_mod._llm_service_instance = original


# ---------------------------------------------------------------------------
# Constructor
# ---------------------------------------------------------------------------


def test_llm_service_raises_when_credentials_missing():
    from api.config import settings

    original_id = settings.cloudflare_account_id
    original_token = settings.cloudflare_api_token
    try:
        settings.cloudflare_account_id = ""
        settings.cloudflare_api_token = ""
        with pytest.raises(ValueError, match="credentials"):
            LLMService()
    finally:
        settings.cloudflare_account_id = original_id
        settings.cloudflare_api_token = original_token


def test_llm_service_builds_correct_endpoint(llm):
    from api.config import settings

    assert settings.cloudflare_account_id in llm.api_endpoint
    assert llm.model in llm.api_endpoint


# ---------------------------------------------------------------------------
# _build_messages (static method)
# ---------------------------------------------------------------------------


def test_build_messages_with_system_prompt_prepends_system_message():
    msgs = LLMService._build_messages("Hello", system_prompt="Be helpful")
    assert msgs[0]["role"] == "system"
    assert msgs[0]["content"] == "Be helpful"
    assert msgs[-1]["role"] == "user"
    assert msgs[-1]["content"] == "Hello"


def test_build_messages_without_system_prompt_skips_system_message():
    msgs = LLMService._build_messages("Hello")
    assert msgs[0]["role"] == "user"
    assert len(msgs) == 1


def test_build_messages_includes_conversation_history():
    history = [
        {"role": "user", "content": "First question"},
        {"role": "assistant", "content": "First answer"},
    ]
    msgs = LLMService._build_messages("Follow-up", conversation_history=history)
    assert len(msgs) == 3  # history[0], history[1], new user msg
    assert msgs[0]["content"] == "First question"
    assert msgs[-1]["content"] == "Follow-up"


def test_build_messages_with_system_and_history_has_correct_order():
    history = [{"role": "user", "content": "Q1"}, {"role": "assistant", "content": "A1"}]
    msgs = LLMService._build_messages("Q2", system_prompt="System", conversation_history=history)
    assert msgs[0]["role"] == "system"
    assert msgs[1]["content"] == "Q1"
    assert msgs[-1]["content"] == "Q2"


# ---------------------------------------------------------------------------
# _extract_text (static method)
# ---------------------------------------------------------------------------


def test_extract_text_handles_standard_format():
    result = LLMService._extract_text({"result": {"response": "Hello world"}})
    assert result == "Hello world"


def test_extract_text_handles_string_result():
    result = LLMService._extract_text({"result": "Direct string"})
    assert result == "Direct string"


def test_extract_text_raises_on_unexpected_format():
    with pytest.raises(Exception, match="Unexpected"):
        LLMService._extract_text({"unexpected": "format"})


# ---------------------------------------------------------------------------
# _parse_flashcards (static method)
# ---------------------------------------------------------------------------


def test_parse_flashcards_extracts_qa_pairs():
    text = (
        "Q: What is Python?\nA: A programming language.\nQ: What is FastAPI?\nA: A web framework."
    )
    cards = LLMService._parse_flashcards(text)
    assert len(cards) == 2
    assert cards[0]["question"] == "What is Python?"
    assert cards[0]["answer"] == "A programming language."


def test_parse_flashcards_returns_empty_list_when_no_match():
    cards = LLMService._parse_flashcards("No Q&A format here")
    assert cards == []


def test_parse_flashcards_handles_multiline_answer():
    text = "Q: Why?\nA: Because\nit works\nQ: How?\nA: Like this."
    cards = LLMService._parse_flashcards(text)
    assert len(cards) >= 1
    assert "Because" in cards[0]["answer"]


# ---------------------------------------------------------------------------
# extract_follow_up_questions
# ---------------------------------------------------------------------------


def test_extract_follow_up_questions_finds_explicit_section(llm):
    response = (
        "Here is the answer.\n\n"
        "Follow-up questions:\n"
        "- What else should I know?\n"
        "- How does this relate to X?\n"
    )
    questions = llm.extract_follow_up_questions(response)
    assert len(questions) >= 1
    assert any("?" in q for q in questions)


def test_extract_follow_up_questions_falls_back_to_question_sentences(llm):
    response = "Paris is the capital of France. Why is it the capital? When did this happen?"
    questions = llm.extract_follow_up_questions(response)
    assert len(questions) >= 1


def test_extract_follow_up_questions_returns_empty_for_no_questions(llm):
    response = "This is a simple declarative statement with no questions."
    questions = llm.extract_follow_up_questions(response)
    assert isinstance(questions, list)


# ---------------------------------------------------------------------------
# generate_response (mocked httpx)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_generate_response_returns_text_on_success(llm):
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json.return_value = {"result": {"response": "Generated text"}}

    mock_client = AsyncMock()
    mock_client.post = AsyncMock(return_value=mock_response)
    mock_async_ctx = AsyncMock()
    mock_async_ctx.__aenter__ = AsyncMock(return_value=mock_client)
    mock_async_ctx.__aexit__ = AsyncMock(return_value=False)

    with patch("services.llm_service.httpx.AsyncClient", return_value=mock_async_ctx):
        result = await llm.generate_response("Hello?")

    assert result == "Generated text"


@pytest.mark.asyncio
async def test_generate_response_raises_on_http_status_error(llm):
    import httpx

    mock_client = AsyncMock()
    mock_request = MagicMock()
    mock_http_response = MagicMock()
    mock_http_response.status_code = 429
    exc = httpx.HTTPStatusError("Rate limited", request=mock_request, response=mock_http_response)
    mock_client.post = AsyncMock(side_effect=exc)
    mock_async_ctx = AsyncMock()
    mock_async_ctx.__aenter__ = AsyncMock(return_value=mock_client)
    mock_async_ctx.__aexit__ = AsyncMock(return_value=False)

    with patch("services.llm_service.httpx.AsyncClient", return_value=mock_async_ctx):
        with pytest.raises(Exception, match="HTTP error"):
            await llm.generate_response("Hello?")


@pytest.mark.asyncio
async def test_generate_response_raises_on_request_error(llm):
    import httpx

    mock_client = AsyncMock()
    mock_client.post = AsyncMock(side_effect=httpx.RequestError("Connection failed"))
    mock_async_ctx = AsyncMock()
    mock_async_ctx.__aenter__ = AsyncMock(return_value=mock_client)
    mock_async_ctx.__aexit__ = AsyncMock(return_value=False)

    with patch("services.llm_service.httpx.AsyncClient", return_value=mock_async_ctx):
        with pytest.raises(Exception, match="request failed"):
            await llm.generate_response("Hello?")


# ---------------------------------------------------------------------------
# generate_flashcards
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_generate_flashcards_returns_parsed_cards(llm):
    flashcard_text = (
        "Q: What is Python?\nA: A programming language.\nQ: What is FastAPI?\nA: A web framework."
    )
    with patch.object(llm, "generate_response", AsyncMock(return_value=flashcard_text)):
        cards = await llm.generate_flashcards("What is Python?", "A language", "Context here")

    assert len(cards) == 2
    assert "Python" in cards[0]["question"]


@pytest.mark.asyncio
async def test_generate_flashcards_falls_back_when_generate_fails(llm):
    with patch.object(llm, "generate_response", AsyncMock(side_effect=Exception("LLM down"))):
        cards = await llm.generate_flashcards("Q?", "A.", "Context")

    assert len(cards) == 1
    assert cards[0]["question"] == "Q?"


@pytest.mark.asyncio
async def test_generate_flashcards_falls_back_when_parsing_returns_empty(llm):
    with patch.object(llm, "generate_response", AsyncMock(return_value="No Q&A format")):
        cards = await llm.generate_flashcards("Q?", "A." * 200, "Context")

    assert len(cards) == 1
    assert cards[0]["question"] == "Q?"
    # Answer should be truncated to 200 chars + ellipsis
    assert "…" in cards[0]["answer"]


# ---------------------------------------------------------------------------
# generate_title
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_generate_title_returns_llm_output(llm):
    with patch.object(
        llm, "generate_response", AsyncMock(return_value="  'Python Web Frameworks'  ")
    ):
        title = await llm.generate_title("Tell me about web frameworks")

    assert title == "Python Web Frameworks"


@pytest.mark.asyncio
async def test_generate_title_falls_back_when_llm_fails(llm):
    with patch.object(llm, "generate_response", AsyncMock(side_effect=Exception("LLM down"))):
        title = await llm.generate_title("A" * 100)

    assert len(title) <= 50


@pytest.mark.asyncio
async def test_generate_title_caps_at_80_chars(llm):
    long_title = "A" * 200
    with patch.object(llm, "generate_response", AsyncMock(return_value=long_title)):
        title = await llm.generate_title("anything")

    assert len(title) <= 80


# ---------------------------------------------------------------------------
# stream_response (mocked httpx SSE)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_stream_response_yields_tokens(llm):
    """stream_response yields tokens from SSE data lines."""
    sse_lines = [
        'data: {"response": "Hello"}',
        'data: {"response": " world"}',
        "data: [DONE]",
    ]

    # Build async mock for the streaming context
    mock_stream_response = AsyncMock()
    mock_stream_response.raise_for_status = MagicMock()

    async def _aiter_lines():
        for line in sse_lines:
            yield line

    mock_stream_response.aiter_lines = _aiter_lines

    mock_stream_cm = AsyncMock()
    mock_stream_cm.__aenter__ = AsyncMock(return_value=mock_stream_response)
    mock_stream_cm.__aexit__ = AsyncMock(return_value=False)

    mock_client = AsyncMock()
    mock_client.stream = MagicMock(return_value=mock_stream_cm)

    mock_client_cm = AsyncMock()
    mock_client_cm.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client_cm.__aexit__ = AsyncMock(return_value=False)

    with patch("services.llm_service.httpx.AsyncClient", return_value=mock_client_cm):
        tokens = []
        async for token in llm.stream_response("Hello?"):
            tokens.append(token)

    assert tokens == ["Hello", " world"]


@pytest.mark.asyncio
async def test_stream_response_skips_non_data_lines(llm):
    """Lines not starting with 'data: ' are skipped."""
    sse_lines = [
        "event: message",
        ": keep-alive",
        'data: {"response": "token"}',
        "data: [DONE]",
    ]

    mock_stream_response = AsyncMock()
    mock_stream_response.raise_for_status = MagicMock()

    async def _aiter_lines():
        for line in sse_lines:
            yield line

    mock_stream_response.aiter_lines = _aiter_lines

    mock_stream_cm = AsyncMock()
    mock_stream_cm.__aenter__ = AsyncMock(return_value=mock_stream_response)
    mock_stream_cm.__aexit__ = AsyncMock(return_value=False)

    mock_client = AsyncMock()
    mock_client.stream = MagicMock(return_value=mock_stream_cm)

    mock_client_cm = AsyncMock()
    mock_client_cm.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client_cm.__aexit__ = AsyncMock(return_value=False)

    with patch("services.llm_service.httpx.AsyncClient", return_value=mock_client_cm):
        tokens = []
        async for token in llm.stream_response("test"):
            tokens.append(token)

    assert tokens == ["token"]


@pytest.mark.asyncio
async def test_stream_response_handles_json_decode_error(llm):
    """Malformed JSON lines are skipped gracefully."""
    sse_lines = [
        "data: not valid json {",
        'data: {"response": "valid"}',
        "data: [DONE]",
    ]

    mock_stream_response = AsyncMock()
    mock_stream_response.raise_for_status = MagicMock()

    async def _aiter_lines():
        for line in sse_lines:
            yield line

    mock_stream_response.aiter_lines = _aiter_lines

    mock_stream_cm = AsyncMock()
    mock_stream_cm.__aenter__ = AsyncMock(return_value=mock_stream_response)
    mock_stream_cm.__aexit__ = AsyncMock(return_value=False)

    mock_client = AsyncMock()
    mock_client.stream = MagicMock(return_value=mock_stream_cm)

    mock_client_cm = AsyncMock()
    mock_client_cm.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client_cm.__aexit__ = AsyncMock(return_value=False)

    with patch("services.llm_service.httpx.AsyncClient", return_value=mock_client_cm):
        tokens = []
        async for token in llm.stream_response("test"):
            tokens.append(token)

    assert tokens == ["valid"]


@pytest.mark.asyncio
async def test_stream_response_skips_empty_token(llm):
    """Entries with empty 'response' field are not yielded."""
    sse_lines = [
        'data: {"response": ""}',
        'data: {"response": "real token"}',
        "data: [DONE]",
    ]

    mock_stream_response = AsyncMock()
    mock_stream_response.raise_for_status = MagicMock()

    async def _aiter_lines():
        for line in sse_lines:
            yield line

    mock_stream_response.aiter_lines = _aiter_lines

    mock_stream_cm = AsyncMock()
    mock_stream_cm.__aenter__ = AsyncMock(return_value=mock_stream_response)
    mock_stream_cm.__aexit__ = AsyncMock(return_value=False)

    mock_client = AsyncMock()
    mock_client.stream = MagicMock(return_value=mock_stream_cm)

    mock_client_cm = AsyncMock()
    mock_client_cm.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client_cm.__aexit__ = AsyncMock(return_value=False)

    with patch("services.llm_service.httpx.AsyncClient", return_value=mock_client_cm):
        tokens = []
        async for token in llm.stream_response("test"):
            tokens.append(token)

    assert tokens == ["real token"]


# ---------------------------------------------------------------------------
# get_llm_service singleton
# ---------------------------------------------------------------------------


def test_get_llm_service_returns_same_instance():
    import services.llm_service as llm_mod

    llm_mod._llm_service_instance = None
    try:
        svc1 = get_llm_service()
        svc2 = get_llm_service()
        assert svc1 is svc2
    finally:
        llm_mod._llm_service_instance = None
