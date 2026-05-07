"""
Document processing worker for Lambda.

This module provides the main document processing pipeline that orchestrates
text extraction, chunking, embedding generation, and storage.
"""

import logging
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from models.chunk import Chunk
from models.document import Document, ProcessingStatus
from models.user import User
from services.email_service import send_document_processed_email
from services.monitoring import get_metrics_collector
from workers.chunking import TextChunker
from workers.embeddings import EmbeddingGenerationError, EmbeddingGenerator
from workers.idempotency import DurableIdempotencyStore, IdempotencyStore, ProcessingState
from workers.text_extraction import TextExtractionError, TextExtractor

logger = logging.getLogger(__name__)


class DocumentProcessingError(Exception):
    """Exception raised when document processing fails."""

    pass


class RetryableError(Exception):
    """Exception for errors that can be retried."""

    pass


class DocumentProcessor:
    """Main document processing pipeline."""

    def __init__(
        self,
        db_session: Session,
        idempotency_store: IdempotencyStore | None = None,
        durable_idempotency_store: DurableIdempotencyStore | None = None,
        text_extractor: TextExtractor | None = None,
        text_chunker: TextChunker | None = None,
        embedding_generator: EmbeddingGenerator | None = None,
        max_retries: int = 3,
        idempotency_source: str = "qstash",
    ):
        """Initialize the document processor.

        Two-tier idempotency:
          * ``idempotency_store`` (Redis ``SET NX``) is the fast path — sub-ms
            dedup that handles 99% of duplicate deliveries.
          * ``durable_idempotency_store`` (Postgres ``INSERT ... ON CONFLICT
            DO NOTHING`` on ``processed_messages``) is the authoritative
            safety net that catches duplicates after Redis key eviction or
            outage. Failures to claim on the DB layer short-circuit
            processing the same way Redis does.

        Args:
            db_session: Database session for storing results
            idempotency_store: Optional Redis-backed fast-path store
            durable_idempotency_store: Optional Postgres-backed durable store
            text_extractor: Optional text extractor
            text_chunker: Optional text chunker
            embedding_generator: Optional embedding generator
            max_retries: Maximum retry attempts for failed processing
            idempotency_source: Label recorded in processed_messages.source
                so ops queries can filter by queue/webhook producer.
        """
        self.db = db_session
        self.idempotency_store = idempotency_store or IdempotencyStore()
        self.durable_idempotency_store = durable_idempotency_store or DurableIdempotencyStore()
        self.idempotency_source = idempotency_source
        self.text_extractor = text_extractor or TextExtractor()
        self.text_chunker = text_chunker or TextChunker()
        self.embedding_generator = embedding_generator or EmbeddingGenerator()
        self.max_retries = max_retries

    def process_document(self, message: dict[str, Any]) -> dict[str, Any]:
        """
        Process a document through the complete pipeline.

        Args:
            message: SQS message containing:
                - document_id: UUID of the document
                - user_id: UUID of the user
                - storage_uri: Storage URI of the document (field name in message: s3_uri for legacy compat)
                - file_type: Type of the file
                - processing_id: Unique idempotency key

        Returns:
            Processing result dictionary
        """
        document_id = UUID(message["document_id"])
        user_id = UUID(message["user_id"])
        s3_uri = message["s3_uri"]
        processing_id = message["processing_id"]

        # Step 1: Atomically claim this processing_id.
        #
        # Two-tier dedup — Redis SET NX (fast path) + Postgres INSERT ...
        # ON CONFLICT DO NOTHING (durable safety net).  If Redis evicts the
        # key or is briefly unavailable, the DB claim still prevents a
        # duplicate from reprocessing the document.  Both must succeed for
        # this worker to own the message.
        if not self.idempotency_store.try_claim(processing_id):
            logger.info(
                "Skipping duplicate (redis) for processing_id=%s document_id=%s",
                processing_id,
                document_id,
            )
            return {
                "success": True,
                "message": "Already processed or in progress",
                "document_id": str(document_id),
            }

        durable_key = f"{self.idempotency_source}:{processing_id}"
        if not self.durable_idempotency_store.try_claim(
            self.db, durable_key, source=self.idempotency_source
        ):
            logger.info(
                "Skipping duplicate (durable) for processing_id=%s document_id=%s",
                processing_id,
                document_id,
            )
            return {
                "success": True,
                "message": "Already processed or in progress",
                "document_id": str(document_id),
            }

        # Get document from database
        document = self.db.query(Document).filter(Document.document_id == document_id).first()

        if not document:
            error_msg = f"Document {document_id} not found"
            self.idempotency_store.mark_processing_id(processing_id, ProcessingState.FAILED)
            raise DocumentProcessingError(error_msg)

        try:
            # Step 2: Update status to PROCESSING
            document.processing_status = ProcessingStatus.PROCESSING
            self.db.commit()

            # Step 3: Extract text
            extracted_text = self.text_extractor.extract_text(s3_uri, document.file_type)

            # Step 3.5: Generate preview (non-fatal — never aborts the RAG pipeline)
            self._generate_preview(document, s3_uri)

            # Step 4: Chunk text
            # For SEMANTIC_EMBEDDING, inject a batch embedding function so the
            # chunker can compute per-sentence similarities to detect topic shifts.
            from models.document import ChunkingStrategy

            embedding_fn = None
            if document.chunking_strategy == ChunkingStrategy.SEMANTIC_EMBEDDING:
                embedding_fn = self._batch_embed_texts

            chunk_data_list = self.text_chunker.chunk_text(
                extracted_text,
                document.chunking_strategy,
                embedding_fn=embedding_fn,
            )

            if not chunk_data_list:
                raise DocumentProcessingError("No chunks generated from text")

            # Step 5: Generate embeddings in batches
            chunks_for_embedding = [
                {
                    "content": chunk.content,
                    "chunk_index": chunk.chunk_index,
                    "token_count": chunk.token_count,
                    "metadata": chunk.metadata,
                }
                for chunk in chunk_data_list
            ]

            embedded_chunks = self.embedding_generator.generate_embeddings(chunks_for_embedding)

            # Step 6: Store chunks in database
            self._store_chunks(embedded_chunks, document_id, user_id)

            # Step 7: Update document status to COMPLETED
            document.processing_status = ProcessingStatus.COMPLETED
            document.total_chunks = len(embedded_chunks)
            document.processed_at = datetime.now(timezone.utc)
            document.error_message = None
            self.db.commit()

            # Mark processing as completed on both idempotency stores so a
            # later retry short-circuits on either tier.
            self.idempotency_store.mark_processing_id(processing_id, ProcessingState.COMPLETED)
            self.durable_idempotency_store.mark_completed(self.db, durable_key)

            # Record successful processing metric
            metrics = get_metrics_collector()
            metrics.record_processing_success()

            # Send document processed notification email (non-blocking)
            user_email = self._get_user_email(user_id)
            if user_email:
                send_document_processed_email(
                    user_email, document.title, ProcessingStatus.COMPLETED
                )

            return {
                "success": True,
                "message": "Document processed successfully",
                "document_id": str(document_id),
                "total_chunks": len(embedded_chunks),
            }

        except (TextExtractionError, EmbeddingGenerationError, DocumentProcessingError) as e:
            # Handle processing failures with retry tracking
            retry_count = document.retry_count or 0

            logger.error(
                f"Document processing failed for {document_id}: {str(e)} "
                f"(attempt {retry_count + 1}/{self.max_retries})"
            )

            # Increment retry count
            document.retry_count = retry_count + 1

            # Check if we've exceeded max retries
            if document.retry_count >= self.max_retries:
                # Max retries exceeded - mark as permanently failed
                document.processing_status = ProcessingStatus.FAILED
                document.error_message = (
                    f"Processing failed after {self.max_retries} attempts: {str(e)}"
                )
                self.db.commit()

                self.idempotency_store.mark_processing_id(processing_id, ProcessingState.FAILED)
                # Clear the durable claim so a manual re-queue with the same
                # processing_id is allowed to retry after permanent failure.
                self.durable_idempotency_store.mark_failed(self.db, durable_key)

                # Record failed processing metric
                metrics = get_metrics_collector()
                metrics.record_processing_failure()

                # Send failure notification email (non-blocking)
                user_email = self._get_user_email(user_id)
                if user_email:
                    send_document_processed_email(
                        user_email,
                        document.title,
                        ProcessingStatus.FAILED,
                        error_message=document.error_message,
                    )

                return {
                    "success": False,
                    "message": f"Processing failed after {self.max_retries} attempts: {str(e)}",
                    "document_id": str(document_id),
                    "retry_count": document.retry_count,
                    "can_retry": False,
                }
            else:
                # Still have retries left
                document.processing_status = ProcessingStatus.FAILED
                document.error_message = f"Processing failed (attempt {document.retry_count}/{self.max_retries}): {str(e)}"
                self.db.commit()

                # Don't mark as permanently failed in idempotency store
                # This allows retry with same processing_id

                return {
                    "success": False,
                    "message": f"Processing failed: {str(e)}",
                    "document_id": str(document_id),
                    "retry_count": document.retry_count,
                    "can_retry": True,
                }

        except Exception as e:
            # Handle unexpected errors
            retry_count = document.retry_count or 0

            logger.exception(
                f"Unexpected error processing document {document_id}: {str(e)} "
                f"(attempt {retry_count + 1}/{self.max_retries})"
            )

            document.processing_status = ProcessingStatus.FAILED
            document.error_message = f"Unexpected error: {str(e)}"
            document.retry_count = retry_count + 1
            self.db.commit()

            self.idempotency_store.mark_processing_id(processing_id, ProcessingState.FAILED)
            self.durable_idempotency_store.mark_failed(self.db, durable_key)

            raise

    def _store_chunks(self, embedded_chunks: list, document_id: UUID, user_id: UUID) -> None:
        """
        Store chunks and their embeddings in Postgres (pgvector).

        Each chunk's embedding is stored directly on the Chunk row, enabling
        pgvector similarity search without a separate vector database.

        Args:
            embedded_chunks: List of EmbeddedChunk objects
            document_id: UUID of the document
            user_id: UUID of the user
        """
        for embedded_chunk in embedded_chunks:
            chunk = Chunk(
                chunk_id=uuid4(),
                document_id=document_id,
                user_id=user_id,
                content=embedded_chunk.content,
                embedding=embedded_chunk.embedding,
                chunk_index=embedded_chunk.chunk_index,
                token_count=embedded_chunk.token_count,
                chunk_metadata=embedded_chunk.metadata,
            )
            self.db.add(chunk)

        self.db.commit()

        logger.info(
            "Stored %d chunks with embeddings in Postgres (document_id=%s)",
            len(embedded_chunks),
            document_id,
        )

    def _batch_embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of texts via the embedding generator.

        Used as the ``embedding_fn`` callback for SEMANTIC_EMBEDDING chunking.
        """
        chunks_input = [
            {"content": t, "chunk_index": i, "token_count": 0, "metadata": {}}
            for i, t in enumerate(texts)
        ]
        embedded = self.embedding_generator.generate_embeddings(chunks_input)
        return [ec.embedding for ec in embedded]

    def _generate_preview(self, document, s3_uri: str) -> None:
        """Generate and persist a preview for the document.

        Runs after text extraction.  Errors are caught and stored as
        preview_status="failed" so they never abort the main pipeline.
        """
        from workers.preview_generator import FILE_TYPE_TO_MIME, generate_preview

        document.preview_status = "processing"
        self.db.commit()

        try:
            mime_type = FILE_TYPE_TO_MIME.get(document.file_type.value, "application/octet-stream")
            result = generate_preview(s3_uri, mime_type)
            document.preview_type = result.get("type")
            document.preview_data = result
            document.preview_status = "completed"
            logger.info(
                "Preview generated document_id=%s type=%s",
                document.document_id,
                result.get("type"),
            )
        except Exception as exc:
            logger.warning(
                "Preview generation failed (non-fatal) document_id=%s error=%s",
                document.document_id,
                exc,
            )
            document.preview_type = "error"
            document.preview_data = {"type": "error", "content": None, "error": str(exc)}
            document.preview_status = "failed"
        finally:
            self.db.commit()

    def _get_user_email(self, user_id: UUID) -> str | None:
        """Return the email address for a user, or None if not found."""
        try:
            user = self.db.query(User).filter(User.user_id == user_id).first()
            return user.email if user else None
        except Exception as exc:
            logger.warning("Could not retrieve email for user %s: %s", user_id, exc)
            return None


def process_document_message(message: dict[str, Any], db_session: Session) -> dict[str, Any]:
    """
    Process a document from a queue message.

    This is the main entry point called by the Supabase Edge Function handler
    via the /internal/process-document endpoint.

    Accepts both ``storage_path`` (new Supabase Storage path) and ``s3_uri``
    (legacy S3 URI) field names for backwards compatibility.

    Args:
        message: Message dictionary with keys: document_id, user_id,
                 storage_path (or s3_uri), file_type, processing_id.
        db_session: Database session.

    Returns:
        Processing result dictionary.
    """
    # Normalise storage field: prefer storage_path, fall back to s3_uri
    if "s3_uri" not in message or not message.get("s3_uri"):
        message = dict(message)
        message["s3_uri"] = message.get("s3_uri") or message.get("storage_path")

    processor = DocumentProcessor(db_session)
    return processor.process_document(message)
