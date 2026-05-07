"""Tests for services.repositories.ChatRepository."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from models.chat import ChatMessage, ChatSession
from services.repositories import ChatRepository


def _make_session(user_id, title="Test"):
    return ChatSession(
        session_id=uuid4(),
        user_id=user_id,
        title=title,
        tutoring_mode="direct_explanation",
        created_at=datetime.now(timezone.utc),
    )


def _make_message(session_id, role="user", content="hello"):
    return ChatMessage(
        message_id=uuid4(),
        session_id=session_id,
        role=role,
        content=content,
        created_at=datetime.now(timezone.utc),
    )


# ---------------------------------------------------------------------------
# Session lookups
# ---------------------------------------------------------------------------


def test_get_session_returns_row_when_owner_matches(db_session, test_user):
    repo = ChatRepository(db_session)
    s = _make_session(test_user.user_id)
    db_session.add(s)
    db_session.flush()

    found = repo.get_session(s.session_id, test_user.user_id)
    assert found is not None
    assert found.session_id == s.session_id


def test_get_session_returns_none_for_other_user(db_session, test_user):
    repo = ChatRepository(db_session)
    s = _make_session(test_user.user_id)
    db_session.add(s)
    db_session.flush()

    other_user = uuid4()
    assert repo.get_session(s.session_id, other_user) is None


def test_list_sessions_newest_first(db_session, test_user):
    repo = ChatRepository(db_session)
    older = _make_session(test_user.user_id, title="old")
    older.created_at = datetime.now(timezone.utc) - timedelta(hours=2)
    newer = _make_session(test_user.user_id, title="new")
    newer.created_at = datetime.now(timezone.utc)
    db_session.add_all([older, newer])
    db_session.flush()

    rows = repo.list_sessions_for_user(test_user.user_id)
    assert rows[0].title == "new"
    assert rows[1].title == "old"


def test_list_sessions_scoped_to_user(db_session, test_user):
    repo = ChatRepository(db_session)
    mine = _make_session(test_user.user_id, title="mine")
    db_session.add(mine)
    db_session.flush()

    other_user_id = uuid4()
    rows = repo.list_sessions_for_user(other_user_id)
    assert rows == []


# ---------------------------------------------------------------------------
# Message lookups
# ---------------------------------------------------------------------------


def test_list_messages_returns_chronological_order(db_session, test_user):
    repo = ChatRepository(db_session)
    s = _make_session(test_user.user_id)
    db_session.add(s)
    db_session.flush()

    m1 = _make_message(s.session_id, content="first")
    m1.created_at = datetime.now(timezone.utc) - timedelta(minutes=2)
    m2 = _make_message(s.session_id, content="second")
    m2.created_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    m3 = _make_message(s.session_id, content="third")
    m3.created_at = datetime.now(timezone.utc)
    db_session.add_all([m3, m1, m2])  # insertion order != chrono
    db_session.flush()

    msgs = repo.list_messages(s.session_id)
    assert [m.content for m in msgs] == ["first", "second", "third"]


def test_count_messages(db_session, test_user):
    repo = ChatRepository(db_session)
    s = _make_session(test_user.user_id)
    db_session.add(s)
    db_session.flush()
    for _ in range(3):
        db_session.add(_make_message(s.session_id))
    db_session.flush()

    assert repo.count_messages(s.session_id) == 3


# ---------------------------------------------------------------------------
# Writes
# ---------------------------------------------------------------------------


def test_save_session_persists_and_returns(db_session, test_user):
    repo = ChatRepository(db_session)
    s = _make_session(test_user.user_id)
    returned = repo.save_session(s)
    assert returned.session_id == s.session_id
    # Visible via subsequent get
    assert repo.get_session(s.session_id, test_user.user_id) is not None


def test_save_message_persists(db_session, test_user):
    repo = ChatRepository(db_session)
    s = repo.save_session(_make_session(test_user.user_id))
    m = repo.save_message(_make_message(s.session_id, content="yo"))

    msgs = repo.list_messages(s.session_id)
    assert len(msgs) == 1
    assert msgs[0].message_id == m.message_id


def test_delete_session_cascades_to_messages(db_session, test_user):
    repo = ChatRepository(db_session)
    s = repo.save_session(_make_session(test_user.user_id))
    repo.save_message(_make_message(s.session_id))
    repo.save_message(_make_message(s.session_id))
    assert repo.count_messages(s.session_id) == 2

    repo.delete_session(s)
    # Cascade via FK ondelete=CASCADE — messages should be gone too.
    assert repo.count_messages(s.session_id) == 0
