"""
Pinecone client singleton for vector storage and retrieval.

Usage:
    from services.pinecone_client import get_pinecone_index
    index = get_pinecone_index()
    index.upsert(vectors=[...])
    results = index.query(vector=..., top_k=10, filter={"user_id": {"$eq": user_id}}, include_metadata=True)
"""

from functools import lru_cache
from pinecone import Pinecone
from api.config import settings


@lru_cache(maxsize=1)
def get_pinecone_index():
    """Return a cached Pinecone Index object for the configured index."""
    pc = Pinecone(api_key=settings.pinecone_api_key)
    return pc.Index(settings.pinecone_index_name)
