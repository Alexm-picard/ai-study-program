"""
Pinecone Index Setup Script

Creates the `study-platform` Pinecone index if it does not already exist.

Required Pinecone index configuration:
  name      = study-platform
  dimension = 1024   (Cloudflare Workers AI @cf/baai/bge-large-en-v1.5)
  metric    = cosine

Usage:
    PINECONE_API_KEY=<your-key> python scripts/setup_pinecone.py

Environment variables:
    PINECONE_API_KEY       - Required. Your Pinecone API key.
    PINECONE_INDEX_NAME    - Optional. Defaults to "study-platform".
"""

import os
import sys
import time

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
PINECONE_API_KEY = os.environ.get("PINECONE_API_KEY", "")
INDEX_NAME = os.environ.get("PINECONE_INDEX_NAME", "study-platform")
DIMENSION = 1024  # Cloudflare Workers AI bge-large-en-v1.5 output dimension
METRIC = "cosine"  # Cosine similarity for semantic search


def main() -> None:
    if not PINECONE_API_KEY:
        print("ERROR: PINECONE_API_KEY environment variable is not set.")
        sys.exit(1)

    try:
        from pinecone import Pinecone, ServerlessSpec
    except ImportError:
        print("ERROR: pinecone-client is not installed. Run: pip install pinecone-client")
        sys.exit(1)

    pc = Pinecone(api_key=PINECONE_API_KEY)

    existing_indexes = [idx.name for idx in pc.list_indexes()]

    if INDEX_NAME in existing_indexes:
        print(f"Index '{INDEX_NAME}' already exists — nothing to do.")
        index = pc.Index(INDEX_NAME)
        stats = index.describe_index_stats()
        print(f"Index stats: {stats}")
        return

    print(f"Creating Pinecone index '{INDEX_NAME}' (dimension={DIMENSION}, metric={METRIC}) ...")

    # Free tier uses serverless spec on AWS us-east-1
    pc.create_index(
        name=INDEX_NAME,
        dimension=DIMENSION,
        metric=METRIC,
        spec=ServerlessSpec(cloud="aws", region="us-east-1"),
    )

    # Wait for the index to become ready
    print("Waiting for index to become ready ...")
    for _ in range(30):
        description = pc.describe_index(INDEX_NAME)
        if description.status.get("ready", False):
            break
        time.sleep(2)
    else:
        print(
            "WARNING: Index did not become ready within 60 seconds. Check the Pinecone dashboard."
        )
        sys.exit(1)

    print(f"Index '{INDEX_NAME}' is ready.")
    index = pc.Index(INDEX_NAME)
    stats = index.describe_index_stats()
    print(f"Index stats: {stats}")


if __name__ == "__main__":
    main()
