"""Tests for services/editor_doc_indexer.py — index_editor_doc."""

import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_chunk_result(content="chunk text", chunk_index=0, token_count=10):
    """Return a mock object resembling a TextChunk namedtuple/dataclass."""
    c = MagicMock()
    c.content = content
    c.chunk_index = chunk_index
    c.token_count = token_count
    return c


def _make_embedded_chunk(content="chunk text", chunk_index=0, embedding=None):
    """Return a mock embedded chunk result."""
    e = MagicMock()
    e.content = content
    e.chunk_index = chunk_index
    e.embedding = embedding or [0.1] * 768
    return e


def _add_user(db_session):
    from models.user import SubscriptionTier, User

    user = User(
        user_id=uuid.uuid4(),
        clerk_user_id=f"clerk_{uuid.uuid4().hex[:8]}",
        email=f"{uuid.uuid4().hex[:6]}@test.com",
        subscription_tier=SubscriptionTier.FREE,
        storage_used=0,
        storage_limit=1024 * 1024,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(user)
    db_session.commit()
    return user


def _add_editor_doc(db_session, user_id):
    """Insert a minimal EditorDocument row."""
    from models.editor_document import EditorDocument

    doc = EditorDocument(
        doc_id=uuid.uuid4(),
        user_id=user_id,
        title="Test Doc",
        content_text="Hello world",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    db_session.add(doc)
    db_session.commit()
    return doc


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_index_editor_doc_skips_empty_content(db_session, test_user):
    """index_editor_doc returns early when content_text is empty."""
    mock_session_local = MagicMock()

    with patch("services.editor_doc_indexer.SessionLocal", return_value=mock_session_local):
        from services.editor_doc_indexer import index_editor_doc

        index_editor_doc(str(uuid.uuid4()), str(test_user.user_id), "")

    # SessionLocal() was called but no chunks should be written
    mock_session_local.query.assert_not_called()


def test_index_editor_doc_skips_whitespace_only_content(db_session, test_user):
    """index_editor_doc returns early when content_text is whitespace only."""
    mock_session_local = MagicMock()

    with patch("services.editor_doc_indexer.SessionLocal", return_value=mock_session_local):
        from services.editor_doc_indexer import index_editor_doc

        index_editor_doc(str(uuid.uuid4()), str(test_user.user_id), "   \n\t  ")

    mock_session_local.query.assert_not_called()


def test_index_editor_doc_skips_when_chunker_returns_nothing():
    """index_editor_doc returns early when chunker produces no chunks."""
    mock_db = MagicMock()
    mock_session_local = MagicMock(return_value=mock_db)

    mock_chunker = MagicMock()
    mock_chunker.chunk_text.return_value = []  # no chunks

    with (
        patch("services.editor_doc_indexer.SessionLocal", mock_session_local),
        patch("services.editor_doc_indexer._chunker", mock_chunker),
    ):
        from services.editor_doc_indexer import index_editor_doc

        index_editor_doc(str(uuid.uuid4()), str(uuid.uuid4()), "Some real content here")

    # db.query should not have been called (returned after empty chunks check)
    mock_db.query.assert_not_called()


def test_index_editor_doc_happy_path():
    """index_editor_doc chunks, embeds, deletes old chunks, inserts new ones, and commits."""
    doc_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())

    mock_db = MagicMock()
    mock_session_local = MagicMock(return_value=mock_db)

    mock_chunk = _make_chunk_result("paragraph one", 0, 5)
    mock_chunker = MagicMock()
    mock_chunker.chunk_text.return_value = [mock_chunk]

    mock_embedded = _make_embedded_chunk("paragraph one", 0, [0.2] * 768)
    mock_generator = MagicMock()
    mock_generator.generate_embeddings.return_value = [mock_embedded]

    # db.query(...).filter(...).delete() — simulate the delete call
    mock_query = MagicMock()
    mock_db.query.return_value = mock_query
    mock_query.filter.return_value = mock_query
    mock_query.delete.return_value = 0

    # db.execute for the UPDATE embedding call
    mock_db.execute.return_value = None

    # db.flush — when called after add, give the row a chunk_id
    def _flush_side_effect():
        # Give each added EditorDocChunk a UUID chunk_id
        for call in mock_db.add.call_args_list:
            row = call[0][0]
            if not hasattr(row, "chunk_id") or row.chunk_id is None:
                row.chunk_id = uuid.uuid4()

    mock_db.flush.side_effect = _flush_side_effect

    with (
        patch("services.editor_doc_indexer.SessionLocal", mock_session_local),
        patch("services.editor_doc_indexer._chunker", mock_chunker),
        patch("services.editor_doc_indexer.get_embedding_generator", return_value=mock_generator),
    ):
        from services.editor_doc_indexer import index_editor_doc

        index_editor_doc(doc_id, user_id, "paragraph one")

    mock_chunker.chunk_text.assert_called_once()
    mock_generator.generate_embeddings.assert_called_once()
    mock_db.commit.assert_called_once()
    mock_db.close.assert_called_once()


def test_index_editor_doc_rolls_back_on_exception():
    """index_editor_doc calls db.rollback() when a DB-level exception occurs after embedding."""
    doc_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())

    mock_db = MagicMock()
    mock_session_local = MagicMock(return_value=mock_db)

    mock_chunk = _make_chunk_result()
    mock_chunker = MagicMock()
    mock_chunker.chunk_text.return_value = [mock_chunk]

    mock_embedded = _make_embedded_chunk("paragraph one", 0, [0.2] * 768)
    mock_generator = MagicMock()
    mock_generator.generate_embeddings.return_value = [mock_embedded]

    # Simulate a DB-level failure after embedding succeeds (e.g. delete raises)
    mock_db.query.side_effect = RuntimeError("database connection lost")

    with (
        patch("services.editor_doc_indexer.SessionLocal", mock_session_local),
        patch("services.editor_doc_indexer._chunker", mock_chunker),
        patch("services.editor_doc_indexer.get_embedding_generator", return_value=mock_generator),
    ):
        from services.editor_doc_indexer import index_editor_doc

        index_editor_doc(doc_id, user_id, "some content")

    mock_db.rollback.assert_called_once()
    mock_db.close.assert_called_once()


def test_index_editor_doc_embedding_exception_returns_early():
    """index_editor_doc returns early (no commit) when generate_embeddings raises."""
    doc_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())

    mock_db = MagicMock()
    mock_session_local = MagicMock(return_value=mock_db)

    mock_chunk = _make_chunk_result()
    mock_chunker = MagicMock()
    mock_chunker.chunk_text.return_value = [mock_chunk]

    mock_generator = MagicMock()
    mock_generator.generate_embeddings.side_effect = Exception("timeout")

    with (
        patch("services.editor_doc_indexer.SessionLocal", mock_session_local),
        patch("services.editor_doc_indexer._chunker", mock_chunker),
        patch("services.editor_doc_indexer.get_embedding_generator", return_value=mock_generator),
    ):
        from services.editor_doc_indexer import index_editor_doc

        index_editor_doc(doc_id, user_id, "some content")

    # Should return early from the embedding exception block — no commit
    mock_db.commit.assert_not_called()
    mock_db.close.assert_called_once()
