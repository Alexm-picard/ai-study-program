"""Database connection and session management."""

from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import QueuePool

from api.config import settings

# Create database engine with optimized connection pooling
# Configuration based on Requirements 16.1 and 16.2 for performance optimization
engine = create_engine(
    settings.database_url,
    poolclass=QueuePool,
    pool_size=20,  # Maximum number of permanent connections
    max_overflow=10,  # Maximum number of connections that can be created beyond pool_size
    pool_timeout=30,  # Seconds to wait before giving up on getting a connection
    pool_recycle=3600,  # Recycle connections after 1 hour to prevent stale connections
    pool_pre_ping=True,  # Verify connections before using them
    echo_pool=False,  # Set to True for debugging connection pool issues
)

# Create session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Base class for models
Base = declarative_base()


def get_db():
    """Get database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_pool_stats():
    """
    Get connection pool statistics for monitoring.

    Returns:
        dict: Pool statistics including size, checked out connections, and overflow
    """
    pool = engine.pool
    return {
        "pool_size": pool.size(),
        "checked_out": pool.checkedout(),
        "overflow": pool.overflow(),
        "total_connections": pool.size() + pool.overflow(),
        "available": pool.size() - pool.checkedout(),
    }
