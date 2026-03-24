# Database Migrations

This directory contains Alembic migrations for the AI Study Platform database schema.

## Overview

The database uses PostgreSQL with the pgvector extension for storing and querying 1536-dimensional embedding vectors.

## Models

### User
- Stores user authentication and subscription information
- Tracks storage usage and limits based on subscription tier
- Supports FREE, PREMIUM, and ENTERPRISE tiers

### Document
- Stores metadata for uploaded study materials
- Tracks processing status (PENDING, PROCESSING, COMPLETED, FAILED)
- Supports multiple file types: PDF, IMAGE, AUDIO, TEXT, DOCX
- Configurable chunking strategies: FIXED_SIZE, SLIDING_WINDOW, SEMANTIC_PARAGRAPH

### Chunk
- Stores document segments with their embeddings
- Uses pgvector for 1536-dimensional embedding vectors (OpenAI ada-002 format)
- Includes HNSW index for efficient similarity search
- Stores metadata as JSON (start/end positions, page numbers, etc.)

### StudySession
- Tracks user study activities
- Records questions asked, flashcards reviewed, and confidence scores
- Stores topics discussed as an array

## Running Migrations

### Apply all pending migrations
```bash
alembic upgrade head
```

### Rollback one migration
```bash
alembic downgrade -1
```

### View migration history
```bash
alembic history
```

### Create a new migration
```bash
alembic revision --autogenerate -m "Description of changes"
```

## Database Connection

The database connection is configured in `alembic.ini` and uses the following default settings:
- Host: localhost
- Port: 5432
- Database: studyplatform
- User: studyuser
- Password: studypass

For production, update the connection string in `alembic.ini` or use environment variables.

## pgvector Extension

The pgvector extension is automatically enabled in the initial migration. It provides:
- `vector` data type for storing embeddings
- HNSW index for approximate nearest neighbor search
- Cosine distance operator (`<=>`) for similarity queries

## Performance Considerations

### HNSW Index Parameters
- `m = 16`: Number of connections per layer (higher = better recall, more memory)
- `ef_construction = 64`: Size of dynamic candidate list (higher = better index quality, slower build)

For production workloads, consider adjusting these parameters based on your data size and query patterns.

### Query Performance
The HNSW index enables sub-second similarity search across millions of vectors. For optimal performance:
- Use the cosine distance operator (`<=>`) in queries
- Filter by `user_id` to ensure data isolation
- Set appropriate `ef_search` parameter for query-time accuracy/speed tradeoff
