"""
One-time migration script: backfill embeddings from Pinecone to pgvector.

This script reads all vectors from Pinecone, matches them to Chunk rows by
chunk_id, and populates the new embedding column in Postgres.

Run after applying migration w7x8y9z0a1b2:
    DIRECT_DATABASE_URL=... python scripts/migrate_pinecone_to_pgvector.py

Environment variables required:
    DATABASE_URL            — Supabase Postgres connection string
    PINECONE_API_KEY        — Pinecone API key (source)
    PINECONE_INDEX_NAME     — Pinecone index name (default: study-platform)
"""

import logging
import os
import sys

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def main() -> None:
    database_url = os.environ.get("DATABASE_URL") or os.environ.get("DIRECT_DATABASE_URL")
    pinecone_api_key = os.environ.get("PINECONE_API_KEY", "")
    pinecone_index_name = os.environ.get("PINECONE_INDEX_NAME", "study-platform")

    if not database_url:
        logger.error("DATABASE_URL or DIRECT_DATABASE_URL environment variable is required")
        sys.exit(1)

    if not pinecone_api_key:
        logger.warning("PINECONE_API_KEY not set — no embeddings will be fetched from Pinecone")
        logger.warning("Run document reprocessing instead to regenerate all embeddings")
        sys.exit(0)

    try:
        from pinecone import Pinecone
    except ImportError:
        logger.error("pinecone package not installed. Run: pip install pinecone>=3.0.3")
        sys.exit(1)

    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import sessionmaker

    engine = create_engine(database_url)
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()

    try:
        # Get all chunk IDs that need embeddings
        result = db.execute(
            text("SELECT chunk_id FROM chunks WHERE embedding IS NULL ORDER BY created_at")
        )
        chunk_ids = [str(row.chunk_id) for row in result.fetchall()]

        if not chunk_ids:
            logger.info("No chunks with NULL embeddings found — migration already complete")
            return

        logger.info("Found %d chunks with NULL embeddings to backfill", len(chunk_ids))

        pc = Pinecone(api_key=pinecone_api_key)
        index = pc.Index(pinecone_index_name)

        # Fetch vectors from Pinecone in batches of 100
        batch_size = 100
        updated = 0
        missing = 0

        for i in range(0, len(chunk_ids), batch_size):
            batch = chunk_ids[i : i + batch_size]

            try:
                fetch_response = index.fetch(ids=batch)
                vectors = fetch_response.get("vectors", {})
            except Exception as exc:
                logger.warning("Failed to fetch batch %d from Pinecone: %s", i // batch_size, exc)
                continue

            for chunk_id in batch:
                if chunk_id not in vectors:
                    missing += 1
                    continue

                vector_values = vectors[chunk_id].get("values", [])
                if not vector_values:
                    missing += 1
                    continue

                embedding_str = f"[{','.join(map(str, vector_values))}]"
                db.execute(
                    text(
                        "UPDATE chunks SET embedding = :embedding::vector WHERE chunk_id = :chunk_id"
                    ),
                    {"embedding": embedding_str, "chunk_id": chunk_id},
                )
                updated += 1

            db.commit()
            logger.info(
                "Progress: %d/%d batches processed (%d updated, %d missing)",
                min(i + batch_size, len(chunk_ids)),
                len(chunk_ids),
                updated,
                missing,
            )

        logger.info(
            "Migration complete: %d chunks backfilled, %d not found in Pinecone",
            updated,
            missing,
        )

        if missing > 0:
            logger.warning(
                "%d chunks were not found in Pinecone. These documents should be reprocessed "
                "via the API: POST /documents/{id}/reprocess",
                missing,
            )

    finally:
        db.close()


if __name__ == "__main__":
    main()
