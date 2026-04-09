"""
RAG indexer for editor documents (StudyDocs).

On each save that changes content_text, this service:
1. Splits the text into ~500-token paragraphs (reuses TextChunker)
2. Generates Cloudflare Workers AI embeddings (reuses EmbeddingGenerator)
3. Upserts to editor_doc_chunks (pgvector) — deletes old chunks first

Called as a FastAPI BackgroundTask from the PATCH /editor-docs/{doc_id} handler
so the HTTP response is not held waiting on the embedding round-trip.
"""

import logging
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from models.database import SessionLocal
from models.document import ChunkingStrategy as CS
from models.editor_doc_chunk import EditorDocChunk
from workers.chunking import TextChunker
from workers.embeddings import get_embedding_generator

logger = logging.getLogger(__name__)

# Reuse the document chunker (semantic-paragraph splits work well for prose)
_chunker = TextChunker()


def index_editor_doc(doc_id: str, user_id: str, content_text: str) -> None:
    """
    Synchronous background task: chunk, embed, and upsert editor doc content.

    Runs in a BackgroundTask thread — safe to use synchronous DB sessions and
    the synchronous EmbeddingGenerator (which uses requests, not httpx).

    Args:
        doc_id:       UUID string of the EditorDocument row
        user_id:      UUID string of the document owner
        content_text: Current plain-text content of the document
    """
    if not content_text or not content_text.strip():
        logger.debug("Skipping RAG index for doc %s — empty content", doc_id)
        return

    db: Session = SessionLocal()
    try:
        doc_uuid = UUID(doc_id)
        user_uuid = UUID(user_id)

        # 1. Chunk
        chunk_strategy = CS.SEMANTIC_PARAGRAPH
        chunks = _chunker.chunk_text(content_text, chunk_strategy)
        if not chunks:
            return

        # 2. Embed (synchronous — runs in BackgroundTask thread)
        generator = get_embedding_generator()
        chunk_dicts = [
            {
                "content": c.content,
                "chunk_index": c.chunk_index,
                "token_count": c.token_count,
                "metadata": {},
            }
            for c in chunks
        ]
        try:
            embedded = generator.generate_embeddings(chunk_dicts)
        except Exception:
            logger.exception("Embedding failed for editor doc %s — skipping index", doc_id)
            return

        # 3. Delete old chunks for this doc
        db.query(EditorDocChunk).filter(EditorDocChunk.doc_id == doc_uuid).delete()
        db.flush()

        # 4. Insert new chunks + set embeddings via raw SQL (pgvector)
        new_chunks: list[EditorDocChunk] = []
        for ec in embedded:
            row = EditorDocChunk(
                doc_id=doc_uuid,
                user_id=user_uuid,
                content=ec.content,
                chunk_index=ec.chunk_index,
            )
            db.add(row)
            new_chunks.append((row, ec.embedding))

        # Flush to get chunk_ids, then set embeddings
        db.flush()
        for row, embedding in new_chunks:
            vec_str = f"[{','.join(map(str, embedding))}]"
            db.execute(
                text("UPDATE editor_doc_chunks SET embedding = :vec WHERE chunk_id = :cid"),
                {"vec": vec_str, "cid": str(row.chunk_id)},
            )

        db.commit()
        logger.info("Indexed editor doc %s — %d chunks", doc_id, len(new_chunks))

    except Exception:
        db.rollback()
        logger.exception("Failed to index editor doc %s", doc_id)
    finally:
        db.close()
