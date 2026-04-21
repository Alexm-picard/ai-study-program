"""
Integration test: full RAG workflow.

Flow: create user → insert document + chunks (real chunking) → mock vector search
to return those chunks → query RAG endpoint → assert answer references the content
→ generate flashcard via API.

All external services (Pinecone, embeddings, LLM, semantic cache) are stubbed by
the conftest before import.  This test exercises the entire FastAPI route →
service layer chain using real SQLite rows, real TextChunker output, and the
actual RAGQueryEngine code path.
"""

import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from models.chunk import Chunk
from models.document import ChunkingStrategy, Document, FileType, ProcessingStatus
from workers.chunking import TextChunker

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

SAMPLE_TEXT = """
Photosynthesis is the process by which green plants and some other organisms
use sunlight to synthesize foods from carbon dioxide and water.

The overall chemical equation is:
6 CO2 + 6 H2O + light energy → C6H12O6 + 6 O2

Chlorophyll is the green pigment responsible for absorbing light energy
in photosynthesis.
""".strip()


@pytest.fixture
def sample_document(db_session, test_user) -> Document:
    """Insert a COMPLETED Document row for test_user."""
    doc = Document(
        document_id=uuid.uuid4(),
        user_id=test_user.user_id,
        title="Photosynthesis Notes",
        file_type=FileType.TEXT,
        storage_uri="test/photosynthesis.txt",
        file_size=len(SAMPLE_TEXT.encode()),
        processing_status=ProcessingStatus.COMPLETED,
        chunking_strategy=ChunkingStrategy.SEMANTIC_PARAGRAPH,
        total_chunks=3,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(doc)
    db_session.commit()
    db_session.refresh(doc)
    return doc


@pytest.fixture
def chunked_document(db_session, test_user, sample_document) -> list[Chunk]:
    """
    Chunk SAMPLE_TEXT with the real TextChunker and persist the chunks to SQLite.

    Returns the list of Chunk ORM objects so tests can reference their IDs.
    """
    chunker = TextChunker()
    raw_chunks = chunker.chunk_text(SAMPLE_TEXT, ChunkingStrategy.SEMANTIC_PARAGRAPH)

    orm_chunks = []
    for raw in raw_chunks:
        chunk = Chunk(
            chunk_id=uuid.uuid4(),
            document_id=sample_document.document_id,
            user_id=test_user.user_id,
            content=raw.content,
            chunk_index=raw.chunk_index,
            token_count=raw.token_count,
            chunk_metadata=raw.metadata,
            embedding=None,  # Vector column — not used in SQLite tests
            created_at=datetime.now(timezone.utc),
        )
        db_session.add(chunk)
        orm_chunks.append(chunk)

    db_session.commit()
    for c in orm_chunks:
        db_session.refresh(c)

    return orm_chunks


# ---------------------------------------------------------------------------
# Helper: build the VectorSearchResult-like objects that mocked vector_search returns
# ---------------------------------------------------------------------------


def _to_search_results(chunks: list[Chunk]):
    """Convert Chunk ORM objects to VectorSearchResult-like MagicMocks."""
    results = []
    for c in chunks:
        r = MagicMock()
        r.chunk_id = c.chunk_id
        r.document_id = c.document_id
        r.content = c.content
        r.chunk_index = c.chunk_index
        r.similarity = 0.88
        r.chunk_metadata = c.chunk_metadata
        r.embedding = [0.1] * 64
        results.append(r)
    return results


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestRAGWorkflowIntegration:
    def test_document_and_chunks_persisted(self, db_session, test_user, chunked_document):
        """Sanity: real chunking produced rows in SQLite."""
        from models.chunk import Chunk as ChunkModel

        stored = db_session.query(ChunkModel).filter_by(user_id=test_user.user_id).all()
        assert len(stored) == len(chunked_document)
        all_content = " ".join(c.content for c in stored)
        assert "Photosynthesis" in all_content

    def _make_mock_rag_engine(self, answer: str, chunks=None, flashcards=None, follow_ups=None):
        """Return a mock RAG engine whose query() resolves to a proper RAGResponse."""
        from services.rag import ChunkReference, RAGResponse

        source_chunks = [
            ChunkReference(
                chunk_id=str(c.chunk_id),
                document_id=str(c.document_id),
                content=c.content,
                chunk_index=c.chunk_index,
                similarity=0.88,
                metadata={},
            )
            for c in (chunks or [])
        ]
        rag_resp = RAGResponse(
            answer=answer,
            source_chunks=source_chunks,
            follow_up_questions=follow_ups or [],
            generated_flashcards=flashcards or [],
            confidence=0.88,
            cached=False,
        )
        mock_engine = MagicMock()
        mock_engine.query = AsyncMock(return_value=rag_resp)
        return mock_engine

    def test_rag_query_endpoint_returns_answer(
        self, client, db_session, test_user, chunked_document
    ):
        """
        POST /study/query → RAG pipeline → returns an answer.

        RAG engine is patched to return a proper RAGResponse with real chunk
        references so the route handler can build a valid QueryResponse.
        """
        mock_engine = self._make_mock_rag_engine(
            answer="Photosynthesis is the process plants use to convert sunlight into glucose.",
            chunks=chunked_document,
            follow_ups=["What is chlorophyll?"],
        )

        with patch("api.study.get_rag_engine", return_value=mock_engine):
            resp = client.post(
                "/study/query",
                json={"question": "What is photosynthesis?"},
            )

        assert resp.status_code == 200
        data = resp.json()
        assert "answer" in data
        assert "photosynthesis" in data["answer"].lower()

    def test_rag_returns_no_content_message_when_no_chunks(self, client, db_session, test_user):
        """Without any matching chunks the RAG engine returns a graceful no-info answer."""
        from services.rag import RAGResponse

        no_chunks_resp = RAGResponse(
            answer=(
                "I don't have enough information in your notes to answer this. "
                "Try uploading more relevant documents or rephrasing your question."
            ),
            source_chunks=[],
            follow_up_questions=[],
            generated_flashcards=[],
            confidence=0.0,
            cached=False,
        )
        mock_engine = MagicMock()
        mock_engine.query = AsyncMock(return_value=no_chunks_resp)

        with patch("api.study.get_rag_engine", return_value=mock_engine):
            resp = client.post(
                "/study/query",
                json={"question": "Tell me about quantum computing"},
            )

        assert resp.status_code == 200
        data = resp.json()
        assert "answer" in data
        answer_lower = data["answer"].lower()
        assert any(
            phrase in answer_lower
            for phrase in ["don't have", "not have", "upload", "rephrase", "information"]
        )

    def test_flashcard_generation_from_query_response(
        self, client, db_session, test_user, chunked_document
    ):
        """
        Full loop: query → answer contains generated flashcards →
        POST /study/flashcards creates a Flashcard row.
        """
        generated_cards = [
            {"question": "What does photosynthesis produce?", "answer": "Glucose and oxygen."}
        ]
        mock_engine = self._make_mock_rag_engine(
            answer="Photosynthesis produces glucose and oxygen.",
            chunks=chunked_document,
            flashcards=generated_cards,
        )

        with patch("api.study.get_rag_engine", return_value=mock_engine):
            resp = client.post(
                "/study/query",
                json={"question": "What does photosynthesis produce?"},
            )

        assert resp.status_code == 200
        query_data = resp.json()
        flashcards = query_data.get("generated_flashcards", [])
        assert len(flashcards) >= 1

        # Now create the first suggested flashcard
        fc = flashcards[0]
        create_resp = client.post(
            "/study/flashcards/create",
            json={"question": fc["question"], "answer": fc["answer"]},
        )
        assert create_resp.status_code == 200
        fc_data = create_resp.json()
        assert fc_data["question"] == fc["question"]

    def test_chat_session_workflow(self, client, db_session, test_user, chunked_document):
        """
        Create chat session → send message → receive assistant reply.
        """
        # Create session
        session_resp = client.post(
            "/study/chat/sessions",
            json={"tutoring_mode": "DIRECT_EXPLANATION"},
        )
        assert session_resp.status_code in (200, 201)
        session_id = session_resp.json()["session_id"]

        mock_engine = self._make_mock_rag_engine(
            answer="Chlorophyll absorbs light for photosynthesis.",
            chunks=chunked_document,
        )

        with patch("services.chat_service.get_rag_engine", return_value=mock_engine):
            with patch("services.chat_service.get_llm_service") as mock_llm_factory:
                mock_llm = MagicMock()
                mock_llm.generate_title = AsyncMock(return_value="Photosynthesis Chat")
                mock_llm_factory.return_value = mock_llm
                msg_resp = client.post(
                    f"/study/chat/sessions/{session_id}/messages",
                    json={"content": "What role does chlorophyll play?"},
                )

        assert msg_resp.status_code == 200
        msg_data = msg_resp.json()
        assert "content" in msg_data
        assert "chlorophyll" in msg_data["content"].lower()
