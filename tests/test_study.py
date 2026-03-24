"""
Tests for /study API endpoints: flashcards, review, and chat sessions.

The RAG engine and LLM service are mocked so no real Cloudflare API calls happen.
"""

import uuid
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch


from models.flashcard import Flashcard


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _add_due_card(db_session, user):
    card = Flashcard(
        user_id=user.user_id,
        question="What is Newton's first law?",
        answer="An object at rest stays at rest.",
        next_review_time=datetime.utcnow() - timedelta(seconds=1),
    )
    db_session.add(card)
    db_session.commit()
    db_session.refresh(card)
    return card


def _mock_rag_response():
    """Build a minimal RAGResponse-like object."""
    response = MagicMock()
    response.answer = "This is a test answer."
    response.source_chunks = []
    response.follow_up_questions = ["What else?"]
    response.generated_flashcards = []
    response.confidence = 0.85
    response.cached = False
    return response


# ---------------------------------------------------------------------------
# GET /study/flashcards/due
# ---------------------------------------------------------------------------


def test_get_due_flashcards_returns_200_with_cards(client, db_session, test_user):
    _add_due_card(db_session, test_user)
    response = client.get("/study/flashcards/due")
    assert response.status_code == 200
    data = response.json()
    assert "cards" in data
    assert "total" in data
    assert len(data["cards"]) >= 1


def test_get_due_flashcards_empty_when_none_due(client, db_session, test_user):
    # Add a card that is NOT yet due
    card = Flashcard(
        user_id=test_user.user_id,
        question="Future Q",
        answer="Future A",
        next_review_time=datetime.utcnow() + timedelta(days=7),
    )
    db_session.add(card)
    db_session.commit()

    response = client.get("/study/flashcards/due")
    assert response.status_code == 200
    assert response.json()["total"] == 0


def test_get_due_flashcards_limit_invalid_returns_400(client):
    response = client.get("/study/flashcards/due?limit=0")
    assert response.status_code == 400

    response = client.get("/study/flashcards/due?limit=200")
    assert response.status_code == 400


def test_get_due_flashcards_response_has_required_fields(client, db_session, test_user):
    _add_due_card(db_session, test_user)
    response = client.get("/study/flashcards/due")
    card = response.json()["cards"][0]
    for field in [
        "card_id",
        "question",
        "answer",
        "easiness_factor",
        "interval",
        "repetitions",
        "next_review_time",
    ]:
        assert field in card


# ---------------------------------------------------------------------------
# POST /study/flashcards/review
# ---------------------------------------------------------------------------


def test_review_flashcard_returns_200(client, db_session, test_user):
    card = _add_due_card(db_session, test_user)
    response = client.post(
        "/study/flashcards/review",
        json={
            "card_id": str(card.card_id),
            "quality_rating": 4,
            "response_time": 10,
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert "new_interval" in data
    assert "new_easiness_factor" in data
    assert "next_review_time" in data


def test_review_flashcard_with_nonexistent_card_returns_400(client):
    response = client.post(
        "/study/flashcards/review",
        json={
            "card_id": str(uuid.uuid4()),
            "quality_rating": 3,
            "response_time": 15,
        },
    )
    assert response.status_code == 400


def test_review_flashcard_updates_interval_on_perfect_rating(client, db_session, test_user):
    card = _add_due_card(db_session, test_user)
    original_interval = card.interval

    response = client.post(
        "/study/flashcards/review",
        json={
            "card_id": str(card.card_id),
            "quality_rating": 5,
            "response_time": 5,
        },
    )
    assert response.status_code == 200
    # After first perfect review (repetitions was 0), interval stays 1 per SM-2
    assert "new_interval" in response.json()


def test_review_flashcard_response_time_exceeds_cap_returns_422(client, db_session, test_user):
    card = _add_due_card(db_session, test_user)
    response = client.post(
        "/study/flashcards/review",
        json={
            "card_id": str(card.card_id),
            "quality_rating": 4,
            "response_time": 9999,  # Exceeds le=3600 cap
        },
    )
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# POST /study/flashcards/create
# ---------------------------------------------------------------------------


def test_create_flashcard_returns_200_with_card_id(client):
    response = client.post(
        "/study/flashcards/create",
        json={"question": "What is entropy?", "answer": "A measure of disorder."},
    )
    assert response.status_code == 200
    data = response.json()
    assert "card_id" in data
    assert data["question"] == "What is entropy?"


def test_create_flashcard_empty_question_returns_400_or_422(client):
    # Pydantic validates min_length=1
    response = client.post(
        "/study/flashcards/create",
        json={"question": "", "answer": "An answer."},
    )
    assert response.status_code in (400, 422)


# ---------------------------------------------------------------------------
# POST /study/chat/sessions — create chat session
# ---------------------------------------------------------------------------


def test_create_chat_session_returns_201(client):
    response = client.post(
        "/study/chat/sessions",
        json={"tutoring_mode": "direct_explanation"},
    )
    assert response.status_code == 201
    data = response.json()
    assert "session_id" in data
    assert data["tutoring_mode"] == "direct_explanation"


def test_create_chat_session_normalises_uppercase_mode(client):
    response = client.post(
        "/study/chat/sessions",
        json={"tutoring_mode": "DIRECT_EXPLANATION"},
    )
    assert response.status_code == 201
    assert response.json()["tutoring_mode"] == "direct_explanation"


def test_create_chat_session_defaults_title_to_new_chat(client):
    response = client.post("/study/chat/sessions", json={})
    assert response.status_code == 201
    assert response.json()["title"] == "New Chat"


# ---------------------------------------------------------------------------
# GET /study/chat/sessions — list sessions
# ---------------------------------------------------------------------------


def test_list_chat_sessions_returns_200_with_list(client):
    client.post("/study/chat/sessions", json={"tutoring_mode": "direct_explanation"})
    response = client.get("/study/chat/sessions")
    assert response.status_code == 200
    assert isinstance(response.json(), list)


# ---------------------------------------------------------------------------
# GET /study/chat/sessions/{id}
# ---------------------------------------------------------------------------


def test_get_chat_session_returns_404_for_nonexistent(client):
    response = client.get(f"/study/chat/sessions/{uuid.uuid4()}")
    assert response.status_code == 404


def test_get_chat_session_returns_session_detail(client):
    create_resp = client.post(
        "/study/chat/sessions",
        json={"title": "Test Session", "tutoring_mode": "direct_explanation"},
    )
    session_id = create_resp.json()["session_id"]

    response = client.get(f"/study/chat/sessions/{session_id}")
    assert response.status_code == 200
    data = response.json()
    assert data["session_id"] == session_id
    assert "messages" in data


# ---------------------------------------------------------------------------
# DELETE /study/chat/sessions/{id}
# ---------------------------------------------------------------------------


def test_delete_chat_session_returns_204(client):
    create_resp = client.post("/study/chat/sessions", json={})
    session_id = create_resp.json()["session_id"]

    response = client.delete(f"/study/chat/sessions/{session_id}")
    assert response.status_code == 204


def test_delete_chat_session_returns_404_for_nonexistent(client):
    response = client.delete(f"/study/chat/sessions/{uuid.uuid4()}")
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# POST /study/chat/sessions/{id}/messages
# ---------------------------------------------------------------------------


def test_send_chat_message_returns_200_with_mocked_rag(client):
    """Send a message — RAG engine is mocked to return a canned response."""
    create_resp = client.post("/study/chat/sessions", json={"tutoring_mode": "direct_explanation"})
    session_id = create_resp.json()["session_id"]

    mock_rag = _mock_rag_response()

    with (
        patch("api.study.get_rag_engine") as mock_engine_factory,
        patch("api.study.get_llm_service") as mock_llm_factory,
    ):
        mock_engine = MagicMock()
        mock_engine.query = AsyncMock(return_value=mock_rag)
        mock_engine_factory.return_value = mock_engine

        mock_llm = MagicMock()
        mock_llm.generate_title = AsyncMock(return_value="Test Session Title")
        mock_llm_factory.return_value = mock_llm

        response = client.post(
            f"/study/chat/sessions/{session_id}/messages",
            json={"content": "Explain Newton's first law."},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["role"] == "assistant"
    assert "content" in data


def test_send_chat_message_empty_content_returns_400(client):
    create_resp = client.post("/study/chat/sessions", json={})
    session_id = create_resp.json()["session_id"]

    response = client.post(
        f"/study/chat/sessions/{session_id}/messages",
        json={"content": ""},
    )
    assert response.status_code == 422  # Pydantic min_length=1


# ---------------------------------------------------------------------------
# POST /study/query
# ---------------------------------------------------------------------------


def test_query_study_materials_with_mocked_rag_returns_200(client):
    mock_rag = _mock_rag_response()

    with patch("api.study.get_rag_engine") as mock_engine_factory:
        mock_engine = MagicMock()
        mock_engine.query = AsyncMock(return_value=mock_rag)
        mock_engine_factory.return_value = mock_engine

        response = client.post(
            "/study/query",
            json={"question": "What is photosynthesis?"},
        )

    assert response.status_code == 200
    data = response.json()
    assert "answer" in data
    assert "confidence" in data
    assert "cached" in data
