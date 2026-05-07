"""
Unit tests for ChatService.

Mocks the RAGEngine and LLMService singletons so no real I/O occurs.
Uses the SQLite in-memory DB from conftest for real persistence.
"""

import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from models.chat import ChatMessage, ChatSession
from services.chat_service import ChatService
from services.rag import RAGResponse

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_session(db_session, test_user, title="New Chat") -> ChatSession:
    session = ChatSession(
        session_id=uuid.uuid4(),
        user_id=test_user.user_id,
        title=title,
        tutoring_mode="DIRECT_EXPLANATION",
    )
    db_session.add(session)
    db_session.commit()
    db_session.refresh(session)
    return session


def _make_rag_response(answer: str = "Test answer", confidence: float = 0.9) -> RAGResponse:
    return RAGResponse(
        answer=answer,
        source_chunks=[],
        follow_up_questions=["What else?"],
        generated_flashcards=[],
        confidence=confidence,
        cached=False,
    )


# ---------------------------------------------------------------------------
# _build_conversation_history
# ---------------------------------------------------------------------------


class TestBuildConversationHistory:
    def test_empty_session_returns_empty_history_and_is_first_true(self, db_session, test_user):
        session = _make_session(db_session, test_user)
        svc = ChatService()
        history, is_first = svc._build_conversation_history(session, db_session)
        assert history == []
        assert is_first is True

    def test_existing_messages_populate_history(self, db_session, test_user):
        session = _make_session(db_session, test_user)
        msg1 = ChatMessage(
            session_id=session.session_id,
            role="user",
            content="Hello",
            created_at=datetime.now(timezone.utc),
        )
        msg2 = ChatMessage(
            session_id=session.session_id,
            role="assistant",
            content="Hi there",
            created_at=datetime.now(timezone.utc),
        )
        db_session.add_all([msg1, msg2])
        db_session.commit()
        db_session.refresh(session)

        svc = ChatService()
        history, is_first = svc._build_conversation_history(session, db_session)
        assert len(history) == 2
        assert history[0] == {"role": "user", "content": "Hello"}
        assert history[1] == {"role": "assistant", "content": "Hi there"}
        assert is_first is False

    def test_history_capped_at_max_turns(self, db_session, test_user):
        session = _make_session(db_session, test_user)
        for i in range(30):
            db_session.add(
                ChatMessage(
                    session_id=session.session_id,
                    role="user" if i % 2 == 0 else "assistant",
                    content=f"msg {i}",
                    created_at=datetime.now(timezone.utc),
                )
            )
        db_session.commit()
        db_session.refresh(session)

        svc = ChatService()
        history, is_first = svc._build_conversation_history(session, db_session)
        assert len(history) <= ChatService.MAX_HISTORY_TURNS
        assert is_first is False


# ---------------------------------------------------------------------------
# send_message — happy path
# ---------------------------------------------------------------------------


class TestSendMessage:
    @pytest.mark.asyncio
    async def test_persists_user_and_assistant_messages(self, db_session, test_user):
        session = _make_session(db_session, test_user)
        rag_resp = _make_rag_response("Photosynthesis converts sunlight to energy.")

        mock_rag = MagicMock()
        mock_rag.query = AsyncMock(return_value=rag_resp)

        with patch("services.chat_service.get_rag_engine", return_value=mock_rag):
            with patch("services.chat_service.get_llm_service") as mock_llm_factory:
                mock_llm = MagicMock()
                mock_llm.generate_title = AsyncMock(return_value="Photosynthesis Q&A")
                mock_llm_factory.return_value = mock_llm

                svc = ChatService()
                result = await svc.send_message(
                    session=session,
                    content="What is photosynthesis?",
                    user_id=test_user.user_id,
                    db=db_session,
                )

        msgs = db_session.query(ChatMessage).filter_by(session_id=session.session_id).all()
        roles = {m.role for m in msgs}
        assert "user" in roles
        assert "assistant" in roles

        assert result.assistant_message.content == "Photosynthesis converts sunlight to energy."
        assert result.rag_response is rag_resp

    @pytest.mark.asyncio
    async def test_auto_titles_first_message(self, db_session, test_user):
        session = _make_session(db_session, test_user)
        rag_resp = _make_rag_response()

        mock_rag = MagicMock()
        mock_rag.query = AsyncMock(return_value=rag_resp)

        with patch("services.chat_service.get_rag_engine", return_value=mock_rag):
            with patch("services.chat_service.get_llm_service") as mock_llm_factory:
                mock_llm = MagicMock()
                mock_llm.generate_title = AsyncMock(return_value="Auto-generated Title")
                mock_llm_factory.return_value = mock_llm

                svc = ChatService()
                await svc.send_message(
                    session=session,
                    content="Explain Newton's laws",
                    user_id=test_user.user_id,
                    db=db_session,
                )

        db_session.refresh(session)
        assert session.title == "Auto-generated Title"

    @pytest.mark.asyncio
    async def test_does_not_auto_title_subsequent_messages(self, db_session, test_user):
        session = _make_session(db_session, test_user, title="Existing Title")
        # Add a prior message so is_first_message=False
        prior = ChatMessage(
            session_id=session.session_id,
            role="user",
            content="prior",
            created_at=datetime.now(timezone.utc),
        )
        db_session.add(prior)
        db_session.commit()
        db_session.refresh(session)

        rag_resp = _make_rag_response()
        mock_rag = MagicMock()
        mock_rag.query = AsyncMock(return_value=rag_resp)

        with patch("services.chat_service.get_rag_engine", return_value=mock_rag):
            with patch("services.chat_service.get_llm_service") as mock_llm_factory:
                mock_llm = MagicMock()
                mock_llm.generate_title = AsyncMock(return_value="Should Not Apply")
                mock_llm_factory.return_value = mock_llm

                svc = ChatService()
                await svc.send_message(
                    session=session,
                    content="A follow-up question",
                    user_id=test_user.user_id,
                    db=db_session,
                )

        db_session.refresh(session)
        # Title should be unchanged because session.title != "New Chat"
        assert session.title == "Existing Title"

    @pytest.mark.asyncio
    async def test_source_chunks_serialized_in_result(self, db_session, test_user):
        session = _make_session(db_session, test_user)

        chunk = MagicMock()
        chunk.chunk_id = uuid.uuid4()
        chunk.document_id = uuid.uuid4()
        chunk.content = "Some chunk content"
        chunk.chunk_index = 0
        chunk.similarity = 0.85

        rag_resp = RAGResponse(
            answer="Answer based on chunks",
            source_chunks=[chunk],
            follow_up_questions=[],
            generated_flashcards=[],
            confidence=0.85,
            cached=False,
        )

        mock_rag = MagicMock()
        mock_rag.query = AsyncMock(return_value=rag_resp)

        with patch("services.chat_service.get_rag_engine", return_value=mock_rag):
            with patch("services.chat_service.get_llm_service") as mock_llm_factory:
                mock_llm = MagicMock()
                mock_llm.generate_title = AsyncMock(return_value="Title")
                mock_llm_factory.return_value = mock_llm

                svc = ChatService()
                result = await svc.send_message(
                    session=session,
                    content="Question with sources",
                    user_id=test_user.user_id,
                    db=db_session,
                )

        assert len(result.source_chunks_data) == 1
        sc = result.source_chunks_data[0]
        assert sc["content"] == "Some chunk content"
        assert sc["similarity"] == 0.85
        assert "chunk_id" in sc
        assert "document_id" in sc

    @pytest.mark.asyncio
    async def test_auto_title_failure_is_non_fatal(self, db_session, test_user):
        """A failing title generation should not propagate — session still saved."""
        session = _make_session(db_session, test_user)
        rag_resp = _make_rag_response()

        mock_rag = MagicMock()
        mock_rag.query = AsyncMock(return_value=rag_resp)

        with patch("services.chat_service.get_rag_engine", return_value=mock_rag):
            with patch("services.chat_service.get_llm_service") as mock_llm_factory:
                mock_llm = MagicMock()
                mock_llm.generate_title = AsyncMock(side_effect=RuntimeError("LLM offline"))
                mock_llm_factory.return_value = mock_llm

                svc = ChatService()
                result = await svc.send_message(
                    session=session,
                    content="My question",
                    user_id=test_user.user_id,
                    db=db_session,
                )

        # Result still returned, title falls back to "New Chat"
        assert result.assistant_message is not None
        db_session.refresh(session)
        assert session.title == "New Chat"

    @pytest.mark.asyncio
    async def test_updates_session_last_message_at(self, db_session, test_user):
        session = _make_session(db_session, test_user)
        before = datetime.now(timezone.utc)

        rag_resp = _make_rag_response()
        mock_rag = MagicMock()
        mock_rag.query = AsyncMock(return_value=rag_resp)

        with patch("services.chat_service.get_rag_engine", return_value=mock_rag):
            with patch("services.chat_service.get_llm_service") as mock_llm_factory:
                mock_llm = MagicMock()
                mock_llm.generate_title = AsyncMock(return_value="T")
                mock_llm_factory.return_value = mock_llm

                svc = ChatService()
                await svc.send_message(
                    session=session,
                    content="Update timestamp test",
                    user_id=test_user.user_id,
                    db=db_session,
                )

        db_session.refresh(session)
        assert session.last_message_at is not None
        # SQLite stores datetimes without timezone info; strip tz for comparison
        last_msg = (
            session.last_message_at.replace(tzinfo=None)
            if session.last_message_at.tzinfo is None
            else session.last_message_at
        )
        assert last_msg >= before.replace(tzinfo=None)
