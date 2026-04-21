"""
Embedding generation and Pinecone upsert service.

This module generates embeddings using Cloudflare Workers AI
(@cf/baai/bge-large-en-v1.5, dimension=1024) and upserts the resulting
vectors into Pinecone with per-chunk metadata for data isolation and
retrieval.

Pinecone vector format:
    {
        "id":     chunk_id,
        "values": [float, ...],   # 1024-dimensional embedding
        "metadata": {
            "user_id":     str,
            "document_id": str,
            "chunk_id":    str,
            "content":     str,
            "chunk_index": int,
        }
    }
"""

import logging
import math
import time
from dataclasses import dataclass
from typing import Optional

import requests

from api.config import settings
from workers.retry_utils import (
    CircuitBreakerError,
    get_embedding_circuit_breaker,
)

logger = logging.getLogger(__name__)


@dataclass
class EmbeddedChunk:
    """Data class for a chunk with its embedding."""

    content: str
    embedding: list[float]
    chunk_index: int
    token_count: int
    metadata: dict


class EmbeddingGenerationError(Exception):
    """Exception raised when embedding generation fails."""

    pass


class EmbeddingTimeoutError(EmbeddingGenerationError):
    """Exception raised when embedding API times out."""

    pass


class EmbeddingGenerator:
    """
    Service for generating embeddings from text chunks and upserting
    them into Pinecone.
    """

    def __init__(
        self,
        model: str = "@cf/baai/bge-large-en-v1.5",
        batch_size: int = 100,
        timeout: int = 30,
    ):
        """
        Initialize the embedding generator.

        Args:
            model: Cloudflare Workers AI embedding model to use
            batch_size: Maximum number of chunks per API call
            timeout: API call timeout in seconds
        """
        self.model = model
        self.batch_size = batch_size
        self.timeout = timeout
        self.circuit_breaker = get_embedding_circuit_breaker()

        self.account_id = settings.cloudflare_account_id
        self.api_token = settings.cloudflare_api_token

        if not self.account_id or not self.api_token:
            raise ValueError("Cloudflare Workers AI credentials not configured")

        self.api_endpoint = (
            f"https://api.cloudflare.com/client/v4/accounts/"
            f"{self.account_id}/ai/run/{self.model}"
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate_embeddings(
        self,
        chunks: list[dict],
        max_retries: int = 3,
    ) -> list[EmbeddedChunk]:
        """
        Generate embeddings for a list of chunks with batching and retry logic.

        Args:
            chunks: List of chunk dicts with 'content', 'chunk_index', etc.
            max_retries: Maximum number of retry attempts

        Returns:
            List of EmbeddedChunk objects with embeddings

        Raises:
            EmbeddingGenerationError: If all retries fail
        """
        if not chunks:
            return []

        embedded_chunks: list[EmbeddedChunk] = []

        for i in range(0, len(chunks), self.batch_size):
            batch = chunks[i : i + self.batch_size]
            batch_embeddings = self._generate_batch_with_retry(batch, max_retries)
            embedded_chunks.extend(batch_embeddings)

        return embedded_chunks

    def generate_single_embedding(self, text: str) -> list[float]:
        """
        Generate embedding for a single text string.

        Args:
            text: Text to embed

        Returns:
            1024-dimensional embedding vector
        """
        chunks = [
            {
                "content": text,
                "chunk_index": 0,
                "token_count": 0,
                "metadata": {},
            }
        ]
        embedded = self.generate_embeddings(chunks)
        return embedded[0].embedding if embedded else []

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _generate_batch_with_retry(
        self,
        batch: list[dict],
        max_retries: int,
    ) -> list[EmbeddedChunk]:
        """Generate embeddings for a batch with exponential backoff retry."""
        last_error: Optional[Exception] = None

        for attempt in range(max_retries):
            try:
                return self.circuit_breaker.call(self._generate_batch, batch)

            except CircuitBreakerError:
                logger.error("Embedding API circuit breaker is OPEN")
                raise EmbeddingGenerationError(
                    "Embedding API is currently unavailable (circuit breaker open)"
                )

            except requests.exceptions.Timeout as e:
                last_error = e
                logger.warning(
                    "Embedding API timeout (attempt %d/%d): %s",
                    attempt + 1,
                    max_retries,
                    str(e),
                )
                if attempt < max_retries - 1:
                    time.sleep(2**attempt)
                else:
                    raise EmbeddingTimeoutError(
                        f"Embedding API timed out after {max_retries} attempts"
                    )

            except requests.exceptions.HTTPError as e:
                last_error = e
                if hasattr(e, "response") and e.response.status_code == 429:
                    logger.warning(
                        "Embedding API rate limit (attempt %d/%d): %s",
                        attempt + 1,
                        max_retries,
                        str(e),
                    )
                    if attempt < max_retries - 1:
                        time.sleep(5 * (2**attempt))
                    else:
                        raise EmbeddingGenerationError(
                            f"Embedding API rate limit exceeded after {max_retries} attempts"
                        )
                else:
                    logger.warning(
                        "Embedding API error (attempt %d/%d): %s",
                        attempt + 1,
                        max_retries,
                        str(e),
                    )
                    if attempt < max_retries - 1:
                        time.sleep(2**attempt)
                    else:
                        raise EmbeddingGenerationError(
                            f"Embedding API error after {max_retries} attempts: {last_error}"
                        )

            except Exception as e:
                last_error = e
                if attempt < max_retries - 1:
                    time.sleep(2**attempt)
                else:
                    raise EmbeddingGenerationError(
                        f"Failed to generate embeddings after {max_retries} attempts: {last_error}"
                    )

        raise EmbeddingGenerationError(f"Unexpected error: {last_error}")

    def _generate_batch(self, batch: list[dict]) -> list[EmbeddedChunk]:
        """Call Cloudflare Workers AI for a single batch of texts."""
        texts = [chunk["content"] for chunk in batch]

        try:
            headers = {
                "Authorization": f"Bearer {self.api_token}",
                "Content-Type": "application/json",
            }
            payload = {"text": texts}

            response = requests.post(
                self.api_endpoint,
                headers=headers,
                json=payload,
                timeout=self.timeout,
            )
            response.raise_for_status()
            result = response.json()

        except requests.exceptions.Timeout:
            raise EmbeddingTimeoutError(
                f"Embedding API call timed out after {self.timeout} seconds"
            )
        except Exception:
            logger.error("Embedding API call failed", exc_info=True)
            raise

        if "result" not in result or "data" not in result["result"]:
            raise EmbeddingGenerationError(f"Unexpected response format: {result}")

        embeddings_data = result["result"]["data"]

        if len(embeddings_data) != len(batch):
            raise EmbeddingGenerationError(
                f"Mismatch in batch size: expected {len(batch)}, got {len(embeddings_data)}"
            )

        embedded_chunks: list[EmbeddedChunk] = []
        for chunk, embedding_array in zip(batch, embeddings_data, strict=False):
            embedding = (
                embedding_array
                if isinstance(embedding_array, list)
                else embedding_array.get("embedding", [])
            )
            self._validate_embedding(embedding)
            embedded_chunks.append(
                EmbeddedChunk(
                    content=chunk["content"],
                    embedding=embedding,
                    chunk_index=chunk["chunk_index"],
                    token_count=chunk["token_count"],
                    metadata=chunk.get("metadata", {}),
                )
            )

        return embedded_chunks

    def _validate_embedding(self, embedding: list[float]) -> None:
        """Validate embedding dimension and normalization."""
        if len(embedding) != 1024:
            raise EmbeddingGenerationError(
                f"Invalid embedding dimension: {len(embedding)}, expected 1024"
            )

        l2_norm = math.sqrt(sum(x * x for x in embedding))
        if not (0.99 <= l2_norm <= 1.01):
            raise EmbeddingGenerationError(
                f"Embedding not normalized: L2 norm = {l2_norm}, expected ~1.0"
            )


# Singleton instance — mirrors the pattern used by get_llm_service() and
# get_rag_engine().  Creating a new EmbeddingGenerator on every call was
# needlessly rebuilding the Cloudflare API endpoint URL and the circuit
# breaker state each request.
_embedding_generator_instance: EmbeddingGenerator | None = None


def get_embedding_generator() -> EmbeddingGenerator:
    """Get singleton instance of EmbeddingGenerator."""
    global _embedding_generator_instance
    if _embedding_generator_instance is None:
        _embedding_generator_instance = EmbeddingGenerator()
    return _embedding_generator_instance
