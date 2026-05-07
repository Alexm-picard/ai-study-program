"""
Unit tests for workers/document_processor.py — DocumentProcessor.

All external services (Pinecone, email, idempotency store, text extractor,
chunker, embedding generator) are mocked. The DB session is also mocked.
These tests import the real module, bypassing the conftest stub.
"""

import importlib
import sys
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest


def _get_real_document_processor_module():
    """Import the real workers.document_processor module, bypassing the conftest stub."""
    original = sys.modules.pop("workers.document_processor", None)
    # Also need the real idempotency module for imports to work
    idempotency_original = sys.modules.pop("workers.idempotency", None)
    # And the real embeddings module
    embeddings_original = sys.modules.pop("workers.embeddings", None)
    try:
        mod = importlib.import_module("workers.document_processor")
        return mod
    finally:
        if original is not None:
            sys.modules["workers.document_processor"] = original
        if idempotency_original is not None:
            sys.modules["workers.idempotency"] = idempotency_original
        if embeddings_original is not None:
            sys.modules["workers.embeddings"] = embeddings_original


@pytest.fixture
def mod():
    return _get_real_document_processor_module()


def _make_document(
    document_id=None,
    user_id=None,
    status=None,
    title="Test Document",
    file_type="PDF",
    chunking_strategy="FIXED_SIZE",
    retry_count=0,
):
    from models.document import ProcessingStatus

    doc = MagicMock()
    doc.document_id = document_id or uuid4()
    doc.user_id = user_id or uuid4()
    doc.processing_status = status or ProcessingStatus.PENDING
    doc.title = title
    doc.file_type = file_type
    doc.chunking_strategy = chunking_strategy
    doc.retry_count = retry_count
    doc.error_message = None
    doc.total_chunks = 0
    doc.processed_at = None
    return doc


def _make_chunk_data(content="chunk text", chunk_index=0):
    chunk = MagicMock()
    chunk.content = content
    chunk.chunk_index = chunk_index
    chunk.token_count = 50
    chunk.metadata = {"strategy": "FIXED_SIZE"}
    return chunk


def _make_embedded_chunk(content="chunk text", chunk_index=0):
    ec = MagicMock()
    ec.content = content
    ec.chunk_index = chunk_index
    ec.token_count = 50
    ec.embedding = [0.1] * 1024
    ec.metadata = {}
    return ec


def _make_message(document_id=None, user_id=None):
    doc_id = document_id or uuid4()
    usr_id = user_id or uuid4()
    return {
        "document_id": str(doc_id),
        "user_id": str(usr_id),
        "s3_uri": f"user/{doc_id}/file.pdf",
        "file_type": "PDF",
        "processing_id": "proc_test_123",
    }


@pytest.fixture
def mock_components():
    """Return all the mocked components for a DocumentProcessor."""
    idempotency = MagicMock()
    idempotency.try_claim.return_value = True

    # DurableIdempotencyStore — default to "claim succeeded" so the success
    # path runs unchanged. Individual tests override .try_claim as needed.
    durable = MagicMock()
    durable.try_claim.return_value = True

    text_extractor = MagicMock()
    text_extractor.extract_text.return_value = "extracted text content"

    text_chunker = MagicMock()
    text_chunker.chunk_text.return_value = [_make_chunk_data()]

    embedding_generator = MagicMock()
    embedding_generator.generate_embeddings.return_value = [_make_embedded_chunk()]

    return {
        "idempotency": idempotency,
        "durable_idempotency": durable,
        "text_extractor": text_extractor,
        "text_chunker": text_chunker,
        "embedding_generator": embedding_generator,
    }


@pytest.fixture
def db_session():
    db = MagicMock()
    doc = _make_document()
    db.query.return_value.filter.return_value.first.return_value = doc
    db.query.return_value.filter.return_value.first.return_value = doc
    return db, doc


@pytest.fixture
def processor(mod, mock_components, db_session):
    db, doc = db_session
    proc = mod.DocumentProcessor(
        db_session=db,
        idempotency_store=mock_components["idempotency"],
        durable_idempotency_store=mock_components["durable_idempotency"],
        text_extractor=mock_components["text_extractor"],
        text_chunker=mock_components["text_chunker"],
        embedding_generator=mock_components["embedding_generator"],
        max_retries=3,
    )
    return proc, db, doc, mock_components


# ---------------------------------------------------------------------------
# DocumentProcessor — initialization
# ---------------------------------------------------------------------------


class TestDocumentProcessorInit:
    def test_creates_with_injected_dependencies(self, mod, mock_components):
        db = MagicMock()
        proc = mod.DocumentProcessor(
            db_session=db,
            idempotency_store=mock_components["idempotency"],
            durable_idempotency_store=mock_components["durable_idempotency"],
            text_extractor=mock_components["text_extractor"],
            text_chunker=mock_components["text_chunker"],
            embedding_generator=mock_components["embedding_generator"],
        )
        assert proc.db is db
        assert proc.max_retries == 3

    def test_uses_default_max_retries(self, mod, mock_components):
        db = MagicMock()
        proc = mod.DocumentProcessor(
            db_session=db,
            idempotency_store=mock_components["idempotency"],
            durable_idempotency_store=mock_components["durable_idempotency"],
            text_extractor=mock_components["text_extractor"],
            text_chunker=mock_components["text_chunker"],
            embedding_generator=mock_components["embedding_generator"],
        )
        assert proc.max_retries == 3


# ---------------------------------------------------------------------------
# process_document — idempotency skip
# ---------------------------------------------------------------------------


class TestProcessDocumentIdempotency:
    def test_returns_already_processed_when_idempotency_claim_fails(self, mod, mock_components):
        mock_components["idempotency"].try_claim.return_value = False
        db = MagicMock()
        doc = _make_document()
        db.query.return_value.filter.return_value.first.return_value = doc

        proc = mod.DocumentProcessor(
            db_session=db,
            idempotency_store=mock_components["idempotency"],
            durable_idempotency_store=mock_components["durable_idempotency"],
            text_extractor=mock_components["text_extractor"],
            text_chunker=mock_components["text_chunker"],
            embedding_generator=mock_components["embedding_generator"],
        )
        msg = _make_message(document_id=doc.document_id, user_id=doc.user_id)
        result = proc.process_document(msg)

        assert result["success"] is True
        assert "Already processed" in result["message"]

    def test_short_circuits_when_redis_claim_fails_without_touching_db_store(
        self, mod, mock_components
    ):
        """Redis fast-path says duplicate -> durable store is never consulted."""
        mock_components["idempotency"].try_claim.return_value = False
        db = MagicMock()
        doc = _make_document()
        db.query.return_value.filter.return_value.first.return_value = doc

        proc = mod.DocumentProcessor(
            db_session=db,
            idempotency_store=mock_components["idempotency"],
            durable_idempotency_store=mock_components["durable_idempotency"],
            text_extractor=mock_components["text_extractor"],
            text_chunker=mock_components["text_chunker"],
            embedding_generator=mock_components["embedding_generator"],
        )
        msg = _make_message(document_id=doc.document_id, user_id=doc.user_id)
        proc.process_document(msg)

        mock_components["durable_idempotency"].try_claim.assert_not_called()

    def test_durable_store_prevents_duplicate_when_redis_evicted(self, mod, mock_components):
        """Redis claim succeeds (key was evicted), DB detects the duplicate."""
        mock_components["idempotency"].try_claim.return_value = True
        mock_components["durable_idempotency"].try_claim.return_value = False
        db = MagicMock()
        doc = _make_document()
        db.query.return_value.filter.return_value.first.return_value = doc

        proc = mod.DocumentProcessor(
            db_session=db,
            idempotency_store=mock_components["idempotency"],
            durable_idempotency_store=mock_components["durable_idempotency"],
            text_extractor=mock_components["text_extractor"],
            text_chunker=mock_components["text_chunker"],
            embedding_generator=mock_components["embedding_generator"],
        )
        msg = _make_message(document_id=doc.document_id, user_id=doc.user_id)
        result = proc.process_document(msg)

        assert result["success"] is True
        assert "Already processed" in result["message"]
        # Text extraction must not have run — durable store short-circuited.
        mock_components["text_extractor"].extract_text.assert_not_called()

    def test_durable_claim_key_includes_source_prefix(self, mod, mock_components):
        """processed_messages.source label must be derivable from the dedup key."""
        mock_components["idempotency"].try_claim.return_value = True
        mock_components["durable_idempotency"].try_claim.return_value = False
        db = MagicMock()
        doc = _make_document()
        db.query.return_value.filter.return_value.first.return_value = doc

        proc = mod.DocumentProcessor(
            db_session=db,
            idempotency_store=mock_components["idempotency"],
            durable_idempotency_store=mock_components["durable_idempotency"],
            text_extractor=mock_components["text_extractor"],
            text_chunker=mock_components["text_chunker"],
            embedding_generator=mock_components["embedding_generator"],
            idempotency_source="stripe",  # non-default to prove it flows through
        )
        msg = _make_message(document_id=doc.document_id, user_id=doc.user_id)
        proc.process_document(msg)

        args, kwargs = mock_components["durable_idempotency"].try_claim.call_args
        # Positional: (db, durable_key); kw: source=...
        assert args[1].startswith("stripe:")
        assert kwargs.get("source") == "stripe"


# ---------------------------------------------------------------------------
# process_document — document not found
# ---------------------------------------------------------------------------


class TestProcessDocumentNotFound:
    def test_raises_document_processing_error_when_document_missing(self, mod, mock_components):
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None

        proc = mod.DocumentProcessor(
            db_session=db,
            idempotency_store=mock_components["idempotency"],
            durable_idempotency_store=mock_components["durable_idempotency"],
            text_extractor=mock_components["text_extractor"],
            text_chunker=mock_components["text_chunker"],
            embedding_generator=mock_components["embedding_generator"],
        )
        msg = _make_message()

        with pytest.raises(mod.DocumentProcessingError, match="not found"):
            proc.process_document(msg)


# ---------------------------------------------------------------------------
# process_document — success path
# ---------------------------------------------------------------------------


class TestProcessDocumentSuccess:
    def _run_with_email_patched(self, mod, proc, msg):
        """Run process_document with email patched."""
        with patch.object(mod, "send_document_processed_email"):
            return proc.process_document(msg)

    def test_returns_success_result(self, processor, mod):
        proc, db, doc, components = processor
        msg = _make_message(document_id=doc.document_id, user_id=doc.user_id)
        result = self._run_with_email_patched(mod, proc, msg)
        assert result["success"] is True
        assert "successfully" in result["message"]

    def test_updates_document_status_to_completed(self, processor, mod):
        from models.document import ProcessingStatus

        proc, db, doc, components = processor
        msg = _make_message(document_id=doc.document_id, user_id=doc.user_id)
        self._run_with_email_patched(mod, proc, msg)
        assert doc.processing_status == ProcessingStatus.COMPLETED

    def test_returns_total_chunks_count(self, processor, mod):
        proc, db, doc, components = processor
        # Return 3 embedded chunks
        components["embedding_generator"].generate_embeddings.return_value = [
            _make_embedded_chunk(f"chunk {i}", i) for i in range(3)
        ]
        components["text_chunker"].chunk_text.return_value = [
            _make_chunk_data(f"chunk {i}", i) for i in range(3)
        ]
        msg = _make_message(document_id=doc.document_id, user_id=doc.user_id)
        result = self._run_with_email_patched(mod, proc, msg)
        assert result["total_chunks"] == 3

    def test_commits_db_after_processing(self, processor, mod):
        proc, db, doc, components = processor
        msg = _make_message(document_id=doc.document_id, user_id=doc.user_id)
        self._run_with_email_patched(mod, proc, msg)
        db.commit.assert_called()

    def test_marks_idempotency_completed(self, processor, mod):
        proc, db, doc, components = processor
        msg = _make_message(document_id=doc.document_id, user_id=doc.user_id)
        self._run_with_email_patched(mod, proc, msg)
        # The idempotency store's mark_processing_id should be called with COMPLETED
        components["idempotency"].mark_processing_id.assert_called()


# ---------------------------------------------------------------------------
# process_document — failure path (retriable errors)
# ---------------------------------------------------------------------------


class TestProcessDocumentFailure:
    def _patch_email(self, mod):
        return (patch.object(mod, "send_document_processed_email"),)

    def test_returns_failure_result_on_text_extraction_error(self, processor, mod):
        from workers.text_extraction import TextExtractionError

        proc, db, doc, components = processor
        components["text_extractor"].extract_text.side_effect = TextExtractionError("PDF corrupt")
        msg = _make_message(document_id=doc.document_id, user_id=doc.user_id)

        (email_p,) = self._patch_email(mod)
        with email_p:
            result = proc.process_document(msg)

        assert result["success"] is False

    def test_marks_document_failed_when_max_retries_exceeded(self, processor, mod):
        from models.document import ProcessingStatus
        from workers.text_extraction import TextExtractionError

        proc, db, doc, components = processor
        doc.retry_count = 2  # Already at max_retries - 1
        components["text_extractor"].extract_text.side_effect = TextExtractionError("always fails")
        msg = _make_message(document_id=doc.document_id, user_id=doc.user_id)

        (email_p,) = self._patch_email(mod)
        with email_p:
            result = proc.process_document(msg)

        assert result["success"] is False
        assert result["can_retry"] is False
        assert doc.processing_status == ProcessingStatus.FAILED

    def test_can_retry_is_true_when_retries_remaining(self, processor, mod):
        from workers.text_extraction import TextExtractionError

        proc, db, doc, components = processor
        doc.retry_count = 0  # First attempt
        components["text_extractor"].extract_text.side_effect = TextExtractionError("temporary")
        msg = _make_message(document_id=doc.document_id, user_id=doc.user_id)

        (email_p,) = self._patch_email(mod)
        with email_p:
            result = proc.process_document(msg)

        assert result["can_retry"] is True

    def test_raises_on_unexpected_exception(self, processor, mod):
        proc, db, doc, components = processor
        components["text_extractor"].extract_text.side_effect = RuntimeError("unexpected crash")
        msg = _make_message(document_id=doc.document_id, user_id=doc.user_id)

        (email_p,) = self._patch_email(mod)
        with email_p, pytest.raises(RuntimeError, match="unexpected crash"):
            proc.process_document(msg)

    def test_raises_when_no_chunks_generated(self, processor, mod):
        proc, db, doc, components = processor
        components["text_chunker"].chunk_text.return_value = []  # Empty chunks
        msg = _make_message(document_id=doc.document_id, user_id=doc.user_id)

        (email_p,) = self._patch_email(mod)
        with email_p:
            result = proc.process_document(msg)

        assert result["success"] is False


# ---------------------------------------------------------------------------
# _get_user_email
# ---------------------------------------------------------------------------


class TestGetUserEmail:
    def _make_proc(self, mod, db):
        return mod.DocumentProcessor(
            db_session=db,
            idempotency_store=MagicMock(),
            text_extractor=MagicMock(),
            text_chunker=MagicMock(),
            embedding_generator=MagicMock(),
        )

    def test_returns_email_when_user_exists(self, mod):
        db = MagicMock()
        mock_user = MagicMock()
        mock_user.email = "test@example.com"
        db.query.return_value.filter.return_value.first.return_value = mock_user

        proc = self._make_proc(mod, db)
        result = proc._get_user_email(uuid4())
        assert result == "test@example.com"

    def test_returns_none_when_user_not_found(self, mod):
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None

        proc = self._make_proc(mod, db)
        result = proc._get_user_email(uuid4())
        assert result is None

    def test_returns_none_on_db_exception(self, mod):
        db = MagicMock()
        db.query.side_effect = Exception("DB error")

        proc = self._make_proc(mod, db)
        result = proc._get_user_email(uuid4())
        assert result is None


# ---------------------------------------------------------------------------
# process_document_message — entry point
# ---------------------------------------------------------------------------


class TestProcessDocumentMessage:
    def test_normalizes_storage_path_to_s3_uri(self, mod):
        """process_document_message fills in s3_uri from storage_path."""
        doc_id = uuid4()
        user_id = uuid4()
        msg = {
            "document_id": str(doc_id),
            "user_id": str(user_id),
            "storage_path": "user/doc/file.pdf",
            "file_type": "PDF",
            "processing_id": "proc_norm_test",
        }

        mock_processor = MagicMock()
        mock_processor.process_document.return_value = {"success": True}

        with patch.object(mod, "DocumentProcessor", return_value=mock_processor):
            db = MagicMock()
            mod.process_document_message(msg, db)

        call_msg = mock_processor.process_document.call_args[0][0]
        assert call_msg.get("s3_uri") == "user/doc/file.pdf"

    def test_keeps_existing_s3_uri(self, mod):
        """process_document_message keeps s3_uri if already present."""
        doc_id = uuid4()
        user_id = uuid4()
        msg = {
            "document_id": str(doc_id),
            "user_id": str(user_id),
            "s3_uri": "s3://bucket/user/doc/file.pdf",
            "file_type": "PDF",
            "processing_id": "proc_s3_test",
        }

        mock_processor = MagicMock()
        mock_processor.process_document.return_value = {"success": True}

        with patch.object(mod, "DocumentProcessor", return_value=mock_processor):
            db = MagicMock()
            mod.process_document_message(msg, db)

        call_msg = mock_processor.process_document.call_args[0][0]
        assert call_msg.get("s3_uri") == "s3://bucket/user/doc/file.pdf"
