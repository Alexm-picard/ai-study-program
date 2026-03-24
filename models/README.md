# Database Models

This directory contains SQLAlchemy models for the AI Study Platform.

## Models Overview

### User (`models/user.py`)
Manages user authentication and subscription information.

**Fields:**
- `user_id`: UUID primary key
- `email`: Unique email address (indexed)
- `password_hash`: Bcrypt hashed password
- `subscription_tier`: FREE, PREMIUM, or ENTERPRISE
- `storage_used`: Current storage usage in bytes
- `storage_limit`: Maximum storage allowed based on tier
- `created_at`: Account creation timestamp
- `last_login_at`: Last login timestamp

**Relationships:**
- One-to-many with Documents
- One-to-many with Chunks
- One-to-many with StudySessions

### Document (`models/document.py`)
Stores metadata for uploaded study materials.

**Fields:**
- `document_id`: UUID primary key
- `user_id`: Foreign key to User (indexed)
- `title`: Document title (max 255 chars)
- `file_type`: PDF, IMAGE, AUDIO, TEXT, or DOCX
- `s3_uri`: S3 storage location
- `file_size`: File size in bytes
- `processing_status`: PENDING, PROCESSING, COMPLETED, or FAILED (indexed)
- `chunking_strategy`: FIXED_SIZE, SLIDING_WINDOW, or SEMANTIC_PARAGRAPH
- `total_chunks`: Number of chunks created
- `created_at`: Upload timestamp
- `processed_at`: Processing completion timestamp
- `error_message`: Error details if processing failed

**Relationships:**
- Many-to-one with User
- One-to-many with Chunks

### Chunk (`models/chunk.py`)
Stores document segments with embeddings for vector search.

**Fields:**
- `chunk_id`: UUID primary key
- `document_id`: Foreign key to Document (indexed)
- `user_id`: Foreign key to User (indexed)
- `content`: Text content of the chunk
- `embedding`: 1536-dimensional vector (pgvector)
- `chunk_index`: Sequential index within document
- `token_count`: Number of tokens in content
- `chunk_metadata`: JSON metadata (start/end positions, page numbers)
- `created_at`: Creation timestamp

**Indexes:**
- HNSW index on `embedding` for fast similarity search
- B-tree indexes on `document_id` and `user_id`

**Relationships:**
- Many-to-one with Document
- Many-to-one with User

### StudySession (`models/study_session.py`)
Tracks user study activities and learning metrics.

**Fields:**
- `session_id`: UUID primary key
- `user_id`: Foreign key to User (indexed)
- `start_time`: Session start timestamp
- `end_time`: Session end timestamp
- `questions_asked`: Number of questions in session
- `flashcards_reviewed`: Number of flashcards reviewed
- `average_confidence`: Average confidence score (0.0-1.0)
- `topics_discussed`: Array of topic strings

**Relationships:**
- Many-to-one with User

## Database Configuration

### Connection
The database connection is configured in `models/database.py` using settings from `api/config.py`.

Default connection:
```
postgresql://studyuser:studypass@localhost:5432/studyplatform
```

### Session Management
Use the `get_db()` function to get a database session:

```python
from models import get_db

def my_function():
    db = next(get_db())
    try:
        # Use db session
        user = db.query(User).first()
    finally:
        db.close()
```

Or use it as a dependency in FastAPI:

```python
from fastapi import Depends
from models import get_db

@app.get("/users")
def get_users(db: Session = Depends(get_db)):
    return db.query(User).all()
```

## pgvector Extension

The `chunks` table uses the pgvector extension for storing and querying embeddings.

### Vector Operations

**Cosine Distance (recommended):**
```python
from sqlalchemy import text

# Find similar chunks
query_embedding = [0.1, 0.2, ...]  # 1536-dimensional vector
results = db.execute(
    text("""
        SELECT chunk_id, content, 1 - (embedding <=> :query) AS similarity
        FROM chunks
        WHERE user_id = :user_id
        ORDER BY embedding <=> :query
        LIMIT 10
    """),
    {"query": query_embedding, "user_id": user_id}
).fetchall()
```

**L2 Distance:**
```python
# Use <-> operator for L2 distance
ORDER BY embedding <-> :query
```

**Inner Product:**
```python
# Use <#> operator for inner product
ORDER BY embedding <#> :query
```

### Index Performance

The HNSW index provides approximate nearest neighbor search with:
- Sub-second query times for millions of vectors
- Configurable accuracy/speed tradeoff via `ef_search` parameter
- Memory-efficient storage

## Migrations

Database migrations are managed with Alembic. See `alembic/README.md` for details.

### Current Migrations
1. **Initial migration**: Creates all tables and enables pgvector extension
2. **HNSW index**: Adds vector similarity index for efficient search

### Running Migrations
```bash
# Apply all migrations
alembic upgrade head

# Rollback one migration
alembic downgrade -1

# Create new migration
alembic revision --autogenerate -m "Description"
```

## Testing

Model tests are in `tests/test_models.py`. Note that tests use SQLite which doesn't support UUID or pgvector types, so they're primarily for basic model validation. Integration tests should use PostgreSQL.

## Data Isolation

All queries must filter by `user_id` to ensure data isolation between users. The models enforce this through:
- Foreign key constraints
- Indexed `user_id` columns
- Relationship definitions

Example:
```python
# Always filter by user_id
user_documents = db.query(Document).filter(Document.user_id == user_id).all()
user_chunks = db.query(Chunk).filter(Chunk.user_id == user_id).all()
```
