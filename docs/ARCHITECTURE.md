# AI Study Platform Architecture

## Overview

The AI Study Platform is a full-stack application that transforms passive note-taking into active learning through evidence-based pedagogical techniques. The architecture is designed for zero-cost deployment using free-tier cloud services while maintaining production-ready scalability and performance.

## High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                         User Interface Layer                         │
│                                                                       │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │                    React Frontend (Vercel)                    │  │
│  │  • Document Upload UI    • Study Session Interface            │  │
│  │  • Flashcard Review      • Google Drive Integration           │  │
│  └──────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────┘
                                    │
                                    │ HTTPS
                                    ▼
┌─────────────────────────────────────────────────────────────────────┐
│                        API Gateway Layer                             │
│                                                                       │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │                  FastAPI Backend (Render)                     │  │
│  │  • Authentication & Authorization                             │  │
│  │  • Document Upload API    • Study Session API                 │  │
│  │  • RAG Query Engine       • Flashcard API                     │  │
│  │  • Google Drive Integration                                   │  │
│  └──────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────┘
         │              │              │              │
         │              │              │              │
         ▼              ▼              ▼              ▼
┌────────────┐  ┌────────────┐  ┌────────────┐  ┌────────────┐
│ Cloudflare │  │    Neon    │  │  Upstash   │  │    AWS     │
│ Workers AI │  │ PostgreSQL │  │   Redis    │  │ Free Tier  │
│            │  │            │  │            │  │            │
│ • LLM      │  │ • pgvector │  │ • Semantic │  │ • S3       │
│ • Embed    │  │ • User DB  │  │   Cache    │  │ • SQS      │
│            │  │ • Chunks   │  │ • Sessions │  │ • DynamoDB │
└────────────┘  └────────────┘  └────────────┘  └────────────┘
```

## Component Architecture

### Frontend Layer (Vercel)

**Technology**: React + TypeScript + Vite

**Responsibilities**:
- User interface for document upload and management
- Study session interface with RAG-powered Q&A
- Flashcard review with spaced repetition
- Google Drive integration UI
- User authentication and profile management

**Deployment**:
- Platform: Vercel (Free tier)
- Build: Automatic on git push
- CDN: Global edge network
- SSL: Automatic HTTPS

### Backend Layer (Render)

**Technology**: FastAPI + Python 3.11

**Responsibilities**:
- RESTful API endpoints
- Authentication & authorization (JWT)
- Document processing orchestration
- RAG query processing
- Spaced repetition scheduling
- Google Drive OAuth integration

**Deployment**:
- Platform: Render (Free tier - 750 hours/month)
- Auto-deploy: On git push
- Health checks: Automatic
- SSL: Automatic HTTPS

### AI/ML Layer (Cloudflare Workers AI)

**Technology**: Cloudflare Workers AI API

**Models**:
- **LLM**: `@cf/meta/llama-3.1-8b-instruct`
  - Context: 8192 tokens
  - Use: RAG response generation, tutoring modes
  - Free tier: 10,000 requests/day

- **Embeddings**: `@cf/baai/bge-large-en-v1.5`
  - Dimensions: 1024
  - Use: Document chunking, semantic search
  - Free tier: 10,000 requests/day

**Responsibilities**:
- Generate embeddings for document chunks
- Generate embeddings for user queries
- Generate RAG responses with context
- Support multiple tutoring modes

### Database Layer (Neon PostgreSQL)

**Technology**: PostgreSQL 15 + pgvector extension

**Schema**:
- `users`: User accounts and subscription tiers
- `documents`: Uploaded documents metadata
- `chunks`: Text chunks with 1024-dimensional embeddings
- `study_sessions`: Study session history
- `flashcards`: Flashcard data (synced with DynamoDB)

**Indexes**:
- HNSW index on `chunks.embedding` for vector similarity search
- B-tree indexes on user_id, document_id for fast lookups

**Deployment**:
- Platform: Neon (Free tier - 512MB storage)
- Auto-suspend: After 5 minutes of inactivity
- Connection pooling: Built-in
- Backups: Automatic

### Cache Layer (Upstash Redis)

**Technology**: Redis 7.x (Serverless)

**Use Cases**:
- **Semantic Cache**: Cache RAG query responses
  - Key format: `cache:{user_id}:{query_hash}`
  - TTL: 1 hour
  - Similarity threshold: 0.95

- **Session Storage**: User session data
  - Key format: `session:{session_id}`
  - TTL: 15 minutes

- **Rate Limiting**: API rate limit tracking
  - Key format: `ratelimit:{user_id}:{endpoint}`
  - TTL: 1 minute

**Deployment**:
- Platform: Upstash (Free tier - 10K commands/day)
- Eviction: allkeys-lru
- TLS: Enabled
- Region: us-east-1

### Storage Layer (AWS S3)

**Technology**: AWS S3

**Use Cases**:
- Raw document storage (PDFs, images, audio)
- Path structure: `s3://bucket/{user_id}/{document_id}/{filename}`
- Lifecycle: Intelligent-Tiering for cost optimization

**Deployment**:
- Free tier: 5GB storage, 20K GET requests/month
- Encryption: SSE-S3 (server-side encryption)
- Versioning: Disabled (to save storage)

### Queue Layer (AWS SQS)

**Technology**: AWS SQS Standard Queue

**Use Cases**:
- Document processing queue
- Message format: `{document_id, user_id, s3_uri, file_type, processing_id}`
- Visibility timeout: 10 minutes
- Dead letter queue: For failed processing

**Deployment**:
- Free tier: 1M requests/month
- Retention: 4 days
- Max message size: 256KB

### NoSQL Layer (AWS DynamoDB)

**Technology**: AWS DynamoDB

**Tables**:

1. **flashcards**
   - Partition key: `card_id` (UUID)
   - GSI: `userId-nextReviewTime-index`
   - Attributes: question, answer, easiness_factor, interval, repetitions
   - TTL: Optional for expired cards

2. **processing-idempotency**
   - Partition key: `processing_id` (UUID)
   - Attributes: status, timestamp
   - TTL: 7 days (automatic cleanup)

**Deployment**:
- Free tier: 25GB storage, 25 RCU/WCU
- On-demand pricing: Pay per request
- Encryption: At rest

## Data Flow Diagrams

### Document Upload and Processing Flow

```
┌──────┐
│ User │
└──┬───┘
   │ 1. Upload document
   ▼
┌─────────────┐
│   React     │
│  Frontend   │
└──────┬──────┘
       │ 2. POST /api/documents/upload
       ▼
┌─────────────┐
│   FastAPI   │
│   Backend   │
└──────┬──────┘
       │ 3. Validate & store
       ▼
┌─────────────┐     4. Store file
│   AWS S3    │◄────────────────┐
└─────────────┘                 │
       │                        │
       │ 5. Push message        │
       ▼                        │
┌─────────────┐                 │
│   AWS SQS   │                 │
└──────┬──────┘                 │
       │ 6. Process message     │
       ▼                        │
┌─────────────┐                 │
│  Document   │                 │
│  Processor  │─────────────────┘
│  (Backend)  │
└──────┬──────┘
       │ 7. Extract text (OCR/Transcribe)
       │ 8. Chunk text
       ▼
┌─────────────┐
│ Cloudflare  │
│ Workers AI  │
│ (Embeddings)│
└──────┬──────┘
       │ 9. Generate embeddings
       ▼
┌─────────────┐
│    Neon     │
│ PostgreSQL  │
│  (pgvector) │
└──────┬──────┘
       │ 10. Store chunks + embeddings
       │ 11. Update document status
       ▼
┌──────┐
│ User │ ← 12. Notify completion
└──────┘
```

### RAG Query Flow

```
┌──────┐
│ User │
└──┬───┘
   │ 1. Ask question
   ▼
┌─────────────┐
│   React     │
│  Frontend   │
└──────┬──────┘
       │ 2. POST /api/study/query
       ▼
┌─────────────┐
│   FastAPI   │
│   Backend   │
└──────┬──────┘
       │ 3. Generate query embedding
       ▼
┌─────────────┐
│ Cloudflare  │
│ Workers AI  │
│ (Embeddings)│
└──────┬──────┘
       │ 4. Query embedding
       ▼
┌─────────────┐
│   Upstash   │
│    Redis    │
│   (Cache)   │
└──────┬──────┘
       │ 5. Check cache (similarity >= 0.95)
       │
       ├─ Cache Hit ──────────────────┐
       │                              │
       └─ Cache Miss                  │
          │                           │
          │ 6. Vector search          │
          ▼                           │
       ┌─────────────┐                │
       │    Neon     │                │
       │ PostgreSQL  │                │
       │  (pgvector) │                │
       └──────┬──────┘                │
              │ 7. Top K chunks       │
              ▼                       │
       ┌─────────────┐                │
       │ Cloudflare  │                │
       │ Workers AI  │                │
       │    (LLM)    │                │
       └──────┬──────┘                │
              │ 8. Generate response  │
              ▼                       │
       ┌─────────────┐                │
       │   Upstash   │                │
       │    Redis    │                │
       │   (Cache)   │                │
       └──────┬──────┘                │
              │ 9. Cache response     │
              ▼                       │
       ┌─────────────┐                │
       │   FastAPI   │◄───────────────┘
       │   Backend   │
       └──────┬──────┘
              │ 10. Return answer
              ▼
       ┌──────┐
       │ User │
       └──────┘
```

### Spaced Repetition Flow

```
┌──────┐
│ User │
└──┬───┘
   │ 1. Request due flashcards
   ▼
┌─────────────┐
│   React     │
│  Frontend   │
└──────┬──────┘
       │ 2. GET /api/flashcards/due
       ▼
┌─────────────┐
│   FastAPI   │
│   Backend   │
└──────┬──────┘
       │ 3. Query due cards
       ▼
┌─────────────┐
│     AWS     │
│  DynamoDB   │
└──────┬──────┘
       │ 4. Cards where next_review_time <= now
       ▼
┌─────────────┐
│   FastAPI   │
│   Backend   │
└──────┬──────┘
       │ 5. Return cards
       ▼
┌──────┐
│ User │ ← 6. Review card
└──┬───┘
   │ 7. Submit quality rating (0-5)
   ▼
┌─────────────┐
│   React     │
│  Frontend   │
└──────┬──────┘
       │ 8. POST /api/flashcards/review
       ▼
┌─────────────┐
│   FastAPI   │
│   Backend   │
└──────┬──────┘
       │ 9. Calculate next interval (SM-2)
       │    - Update easiness factor
       │    - Calculate new interval
       │    - Set next review time
       ▼
┌─────────────┐
│     AWS     │
│  DynamoDB   │
└──────┬──────┘
       │ 10. Update card
       ▼
┌──────┐
│ User │ ← 11. Next card
└──────┘
```

## Security Architecture

### Authentication Flow

```
┌──────┐
│ User │
└──┬───┘
   │ 1. Login (email + password)
   ▼
┌─────────────┐
│   React     │
│  Frontend   │
└──────┬──────┘
       │ 2. POST /api/auth/login
       ▼
┌─────────────┐
│   FastAPI   │
│   Backend   │
└──────┬──────┘
       │ 3. Verify credentials (bcrypt)
       ▼
┌─────────────┐
│    Neon     │
│ PostgreSQL  │
└──────┬──────┘
       │ 4. User record
       ▼
┌─────────────┐
│   FastAPI   │
│   Backend   │
└──────┬──────┘
       │ 5. Generate JWT tokens
       │    - Access token (1 hour)
       │    - Refresh token (30 days)
       ▼
┌─────────────┐
│   React     │
│  Frontend   │
└──────┬──────┘
       │ 6. Store tokens (localStorage)
       │ 7. Include in Authorization header
       ▼
┌──────┐
│ User │
└──────┘
```

### Data Isolation

All queries are scoped by `user_id`:

```sql
-- Vector search with user isolation
SELECT chunk_id, content, embedding,
       1 - (embedding <=> $1) AS similarity
FROM chunks
WHERE user_id = $2  -- User isolation
  AND 1 - (embedding <=> $1) >= $3
ORDER BY embedding <=> $1
LIMIT $4;

-- Document listing with user isolation
SELECT * FROM documents
WHERE user_id = $1  -- User isolation
ORDER BY created_at DESC;

-- Flashcard queries with user isolation
-- DynamoDB GSI: userId-nextReviewTime-index
```

### Encryption

- **In Transit**: TLS 1.3 for all connections
- **At Rest**:
  - S3: SSE-S3 encryption
  - PostgreSQL: Neon encryption at rest
  - DynamoDB: Encryption at rest
  - Redis: Upstash TLS encryption

## Scalability Considerations

### Horizontal Scaling

**Frontend (Vercel)**:
- Automatic CDN distribution
- Edge caching
- Serverless functions

**Backend (Render)**:
- Free tier: 1 instance
- Paid tier: Multiple instances with load balancing
- Auto-scaling based on CPU/memory

**Database (Neon)**:
- Connection pooling (built-in)
- Read replicas (paid tier)
- Auto-suspend when idle

**Cache (Upstash)**:
- Serverless (automatic scaling)
- Global replication (paid tier)

### Performance Optimization

**Vector Search**:
- HNSW index for approximate nearest neighbor search
- O(log n) query time vs O(n) for exact search
- Trade-off: 95%+ recall with 10x speedup

**Semantic Cache**:
- 40%+ cache hit rate reduces LLM costs
- Redis in-memory storage for <10ms latency
- TTL-based expiration prevents stale data

**Connection Pooling**:
- PostgreSQL: 5 connections max (free tier)
- Redis: 10 connections max
- Reuse connections across requests

## Cost Analysis

### Free Tier Limits

| Service | Free Tier | Usage Pattern | Cost if Exceeded |
|---------|-----------|---------------|------------------|
| Cloudflare Workers AI | 10K req/day | ~300 queries/day | $0.01 per 1K |
| Neon PostgreSQL | 512MB storage | ~5K documents | $19/mo (Launch) |
| Upstash Redis | 10K cmd/day | ~300 queries/day | $0.2 per 100K |
| AWS S3 | 5GB, 20K GET | ~1K documents | $0.023 per GB |
| AWS SQS | 1M req/month | ~30K docs/month | $0.40 per 1M |
| AWS DynamoDB | 25GB, 25 RCU/WCU | ~100K flashcards | $0.25 per GB |
| Render | 750 hours/month | 1 instance | $7/mo (Starter) |
| Vercel | Unlimited | Personal projects | $20/mo (Pro) |

### Estimated Costs for Different Scales

**Demo/Portfolio (< 10 users)**:
- Total: $0/month (within all free tiers)

**Small Production (< 100 users)**:
- Total: $0-10/month (may exceed some free tiers)

**Medium Production (< 1000 users)**:
- Total: $50-100/month (need paid tiers)

## Monitoring and Observability

### Metrics to Track

**Application Metrics**:
- API response times (P50, P95, P99)
- Error rates by endpoint
- Cache hit rates
- Document processing times

**Infrastructure Metrics**:
- Database connection pool utilization
- Redis memory usage
- S3 storage usage
- SQS queue depth

**Business Metrics**:
- Active users
- Documents processed
- Queries per user
- Flashcard retention rates

### Logging Strategy

**Structured Logging**:
```python
{
  "timestamp": "2024-01-15T10:30:00Z",
  "level": "INFO",
  "service": "api",
  "endpoint": "/api/study/query",
  "user_id": "uuid",
  "duration_ms": 1234,
  "cache_hit": true
}
```

**Log Aggregation**:
- Render: Built-in log viewer
- External: Consider Papertrail (free tier) or Logtail

### Alerting

**Critical Alerts**:
- API error rate > 1%
- Database connection pool exhausted
- Free tier limits approaching (80%)
- Document processing failures

**Warning Alerts**:
- Cache hit rate < 30%
- Slow queries (> 5 seconds)
- High memory usage (> 80%)

## Deployment Architecture

### CI/CD Pipeline

```
┌──────────────┐
│  Git Push    │
│  (main)      │
└──────┬───────┘
       │
       ├─────────────────────┬─────────────────────┐
       │                     │                     │
       ▼                     ▼                     ▼
┌──────────────┐      ┌──────────────┐    ┌──────────────┐
│   Vercel     │      │    Render    │    │  Alembic     │
│   Build      │      │    Build     │    │  Migration   │
└──────┬───────┘      └──────┬───────┘    └──────┬───────┘
       │                     │                     │
       │ Build React         │ Build FastAPI       │ Run migrations
       │ Run tests           │ Run tests           │ Update schema
       │                     │                     │
       ▼                     ▼                     ▼
┌──────────────┐      ┌──────────────┐    ┌──────────────┐
│   Deploy     │      │   Deploy     │    │   Complete   │
│   to CDN     │      │   to Render  │    │              │
└──────────────┘      └──────────────┘    └──────────────┘
```

### Environment Configuration

**Development**:
- Local PostgreSQL + Redis
- LocalStack for AWS services (optional)
- Cloudflare Workers AI (free tier)

**Staging**:
- Neon PostgreSQL (separate database)
- Upstash Redis (separate instance)
- AWS Free Tier (separate resources)
- Render (separate service)

**Production**:
- Neon PostgreSQL (production database)
- Upstash Redis (production instance)
- AWS Free Tier (production resources)
- Render (production service)
- Vercel (production deployment)

## Disaster Recovery

### Backup Strategy

**Database (Neon)**:
- Automatic backups (point-in-time recovery)
- Retention: 7 days (free tier)
- Manual backups: `pg_dump` to S3

**Documents (S3)**:
- Versioning: Disabled (to save storage)
- Cross-region replication: Not enabled (free tier)
- Manual backups: Periodic S3 sync

**DynamoDB**:
- Point-in-time recovery: Enabled
- On-demand backups: Manual
- Retention: 35 days

### Recovery Procedures

**Database Failure**:
1. Restore from Neon backup (< 1 hour)
2. Run Alembic migrations if needed
3. Verify data integrity

**S3 Failure**:
1. Documents are lost (no backup in free tier)
2. Users can re-upload documents
3. Consider enabling versioning for production

**Application Failure**:
1. Render auto-restarts failed services
2. Health checks detect issues
3. Manual restart if needed

## Future Enhancements

### Planned Improvements

1. **Lambda Workers**: Move document processing to AWS Lambda
2. **WebSocket Support**: Real-time updates for document processing
3. **Multi-region Deployment**: Reduce latency for global users
4. **Advanced Caching**: Implement Redis Cluster for better performance
5. **Monitoring Dashboard**: Custom dashboard for metrics visualization
6. **A/B Testing**: Test different LLM models and prompts
7. **Mobile App**: React Native mobile application

### Scalability Roadmap

**Phase 1: Current (Free Tier)**
- Support: < 100 users
- Cost: $0/month

**Phase 2: Small Production**
- Support: < 1,000 users
- Upgrade: Neon Launch, Upstash Pro
- Cost: ~$30/month

**Phase 3: Medium Production**
- Support: < 10,000 users
- Upgrade: Render Standard, Neon Scale
- Cost: ~$100/month

**Phase 4: Large Production**
- Support: > 10,000 users
- Upgrade: Dedicated infrastructure
- Cost: ~$500+/month

## References

- [Neon PostgreSQL Documentation](https://neon.tech/docs)
- [Upstash Redis Documentation](https://docs.upstash.com/redis)
- [Cloudflare Workers AI Documentation](https://developers.cloudflare.com/workers-ai/)
- [AWS Free Tier Documentation](https://aws.amazon.com/free/)
- [Render Documentation](https://render.com/docs)
- [Vercel Documentation](https://vercel.com/docs)
- [pgvector Documentation](https://github.com/pgvector/pgvector)
- [FastAPI Documentation](https://fastapi.tiangolo.com/)
