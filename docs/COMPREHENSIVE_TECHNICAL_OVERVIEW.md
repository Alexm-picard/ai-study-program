# AI Study Platform - Comprehensive Technical Overview

> **REMOVED 2026-05-08:** The Google Drive integration described in Section 4 ("Google Drive Integration Flow") and elsewhere in this document was removed to avoid Google OAuth verification requirements. Those sections are retained for historical reference only and no longer reflect the running system.

## What Is This Application?

The AI Study Platform is an educational SaaS application that transforms passive note-taking into active learning through AI-powered study tools. Students upload their study materials (PDFs, images, audio recordings, text documents), and the platform uses artificial intelligence to help them learn more effectively through:

1. **AI-Powered Q&A**: Ask questions about your notes and get intelligent answers using RAG (Retrieval-Augmented Generation)
2. **Smart Flashcards**: Automatically generated flashcards with spaced repetition scheduling using the SM-2 algorithm
3. **Multiple Learning Modes**: Socratic questioning, direct explanations, active recall, and flashcard generation
4. **Cost Optimization**: Semantic caching reduces AI API costs by 40%
5. **Google Drive Integration**: Import documents directly from Google Drive

## Core Problem It Solves

Traditional note-taking is passive - students write notes but don't actively engage with the material. This platform makes learning active by:
- Enabling students to query their notes conversationally
- Automatically creating study materials (flashcards)
- Scheduling reviews at optimal intervals for long-term retention
- Providing different tutoring approaches based on learning style

## Technology Stack

### Backend Technologies

**Primary Language**: Python 3.10+
- **Web Framework**: FastAPI (async ASGI framework)
  - Used for: REST API endpoints, request handling, middleware
  - Why: High performance, automatic API documentation, async support

- **ORM**: SQLAlchemy 2.0 with Alembic
  - Used for: Database interactions, migrations
  - Why: Mature, supports async, type-safe

- **Validation**: Pydantic v2
  - Used for: Request/response validation, settings management
  - Why: Fast, integrates with FastAPI, type hints

- **Testing**: pytest, pytest-asyncio, Hypothesis
  - Used for: Unit tests, integration tests, property-based testing
  - Why: Industry standard, excellent async support

### Frontend Technologies

**Primary Language**: TypeScript 5.0+
- **Framework**: React 18+
  - Used for: UI components, user interface
  - Why: Component-based, large ecosystem, excellent developer experience

- **Build Tool**: Vite
  - Used for: Fast development builds, hot module replacement
  - Why: Much faster than webpack, modern tooling

- **State Management**: React Context API
  - Used for: Global state (auth, user data)
  - Why: Built-in, sufficient for app needs

- **HTTP Client**: Axios
  - Used for: API calls with interceptors
  - Why: Automatic request/response transformation, interceptors for auth

- **Routing**: React Router v6
  - Used for: Client-side routing
  - Why: Standard React routing library

- **UI Framework**: Material-UI or Tailwind CSS
  - Used for: Styled components, responsive design
  - Why: Pre-built components, accessibility support

### Databases and Storage

**1. Aurora PostgreSQL 15 (Primary Database)**
- **Used for**: User data, documents, chunks with embeddings
- **Why**: Relational data, ACID compliance, pgvector extension for similarity search
- **Key Features**:
  - pgvector extension for vector similarity search
  - Automatic backups and point-in-time recovery
  - Read replicas for scaling queries
  - Partitioning by user_id for data isolation

**2. Redis 7 (Cache Layer)**
- **Used for**: Semantic caching, session storage, rate limiting
- **Why**: In-memory speed, supports complex data structures
- **Key Features**:
  - Semantic cache stores query embeddings and responses
  - TTL (time-to-live) for automatic expiration
  - LRU eviction policy
  - Cluster mode for horizontal scaling

**3. DynamoDB (NoSQL)**
- **Used for**: Flashcards, idempotency tracking
- **Why**: Serverless, automatic scaling, single-digit millisecond latency
- **Key Features**:
  - GSI (Global Secondary Index) on (userId, nextReviewTime) for efficient queries
  - TTL for automatic card expiration
  - On-demand capacity mode

**4. Amazon S3 (Object Storage)**
- **Used for**: Raw document storage (PDFs, images, audio files)
- **Why**: Unlimited storage, high durability (99.999999999%), cost-effective
- **Key Features**:
  - Server-side encryption (SSE-S3)
  - Intelligent-Tiering for cost optimization
  - Versioning enabled
  - Lifecycle policies for archival

**5. Amazon SQS (Message Queue)**
- **Used for**: Asynchronous document processing queue
- **Why**: Decouples upload from processing, enables horizontal scaling
- **Key Features**:
  - FIFO or standard queues
  - Dead letter queue for failed messages
  - Visibility timeout for processing locks

### External AI Services

**1. OpenAI API**
- **GPT-4** (Chat Completion)
  - Used for: Generating answers to student questions
  - Cost: $0.03 per 1K input tokens, $0.06 per 1K output tokens
  - Why: Best-in-class language understanding and generation

- **text-embedding-ada-002** (Embeddings)
  - Used for: Converting text to 1536-dimensional vectors
  - Cost: $0.0001 per 1K tokens
  - Why: High quality embeddings for semantic search

**2. AWS Textract**
- **Used for**: OCR (Optical Character Recognition) on PDFs and images
- **Cost**: $0.0015 per page
- **Why**: Accurate text extraction, handles tables and forms

**3. AWS Transcribe**
- **Used for**: Speech-to-text for audio files (lecture recordings)
- **Cost**: $0.024 per minute
- **Why**: Accurate transcription, supports multiple languages

**4. Google OAuth / Drive API**
- **Used for**: Authentication and document import from Google Drive
- **Cost**: Free (within quotas)
- **Why**: Users already store documents in Drive

### Infrastructure (AWS)

**1. AWS Lambda**
- **Used for**: Document processing workers, budget monitoring
- **Why**: Serverless, automatic scaling, pay per execution
- **Configuration**: 1024MB memory, 5-minute timeout

**2. ECS or App Runner**
- **Used for**: Running FastAPI application
- **Why**: Container-based, automatic scaling, managed service

**3. Application Load Balancer**
- **Used for**: Distributing traffic, SSL termination
- **Why**: Health checks, path-based routing, WebSocket support

**4. Route 53**
- **Used for**: DNS management
- **Why**: Integrated with AWS, health checks, routing policies

**5. CloudWatch**
- **Used for**: Logging, metrics, alarms
- **Why**: Native AWS integration, custom metrics

**6. AWS Secrets Manager**
- **Used for**: Storing API keys, database credentials
- **Why**: Automatic rotation, encryption, audit logging

**7. Terraform**
- **Used for**: Infrastructure as Code
- **Why**: Declarative, version controlled, reproducible

## How The Application Works

### 1. Document Upload and Processing Flow

**Step 1: User Uploads Document**
```
User → React Frontend → FastAPI → S3 Storage
```
- User selects file (PDF, image, audio, text)
- Frontend validates file type and size
- FastAPI generates signed S3 URL
- File uploaded directly to S3
- Document record created in PostgreSQL with status "PENDING"

**Step 2: Asynchronous Processing**
```
FastAPI → SQS Queue → Lambda Worker
```
- FastAPI pushes message to SQS with document details
- Returns 202 Accepted to user immediately
- Lambda worker picks up message from queue
- Checks idempotency (prevents duplicate processing)

**Step 3: Text Extraction**
```
Lambda → AWS Textract/Transcribe → Extracted Text
```
- PDF/Image: AWS Textract extracts text via OCR
- Audio: AWS Transcribe converts speech to text
- Text/DOCX: Direct text extraction
- Updates document status to "PROCESSING"

**Step 4: Text Chunking**
```
Extracted Text → Chunking Algorithm → Chunks
```
- Text split into overlapping chunks (500 tokens with 50 token overlap)
- Three strategies: Fixed Size, Sliding Window, Semantic Paragraph
- Each chunk gets sequential index and metadata (page number, position)

**Step 5: Embedding Generation**
```
Chunks → OpenAI API (batches of 100) → 1536-dimensional vectors
```
- Chunks sent to OpenAI text-embedding-ada-002 in batches
- Each chunk converted to 1536-dimensional vector
- Vectors normalized (L2 norm ≈ 1.0)
- Retry logic with exponential backoff (3 attempts)

**Step 6: Storage**
```
Chunks + Embeddings → PostgreSQL (pgvector)
```
- Chunks and embeddings stored in PostgreSQL
- pgvector extension enables similarity search
- Document status updated to "COMPLETED"
- User notified via WebSocket or polling

### 2. Study Session Query Flow (RAG Pipeline)

**Step 1: User Asks Question**
```
User → React Frontend → FastAPI
```
- User types question (max 1000 characters)
- Selects tutoring mode (Socratic, Direct, Active Recall, Flashcard)
- Frontend sends POST request to `/study/query`

**Step 2: Query Embedding**
```
Question → OpenAI API → 1536-dimensional vector
```
- Question converted to embedding using same model as documents
- Enables semantic similarity comparison

**Step 3: Cache Check (Exact Match)**
```
Query Text → Redis → Cached Response?
```
- Check Redis for exact text match
- Key format: `exact_cache:{user_id}:{hash(query_text)}`
- If found: Return cached response immediately (< 2 seconds)

**Step 4: Cache Check (Semantic Similarity)**
```
Query Embedding → Redis → Similar Query?
```
- If no exact match, check for semantically similar queries
- Calculate cosine similarity with cached query embeddings
- Threshold: 0.95 (very high similarity required)
- If found: Return cached response

**Step 5: Vector Similarity Search**
```
Query Embedding → PostgreSQL (pgvector) → Top 10 Relevant Chunks
```
- SQL query using pgvector's cosine similarity operator `<=>`
- Filters by user_id (data isolation)
- Returns top 10 chunks with similarity >= 0.7
- Sorted by similarity descending

**Step 6: Reranking**
```
Top 10 Chunks → Cross-Encoder → Top 5 Chunks
```
- Rerank chunks for better relevance
- Currently: Simple top-5 selection
- Production: Use cross-encoder model (ms-marco-MiniLM)

**Step 7: Prompt Construction**
```
Question + Top 5 Chunks + Tutoring Mode → Formatted Prompt
```
- Build context from chunk content
- Add system instructions based on tutoring mode:
  - Socratic: "Guide with questions, don't give direct answers"
  - Direct: "Provide clear explanations with citations"
  - Active Recall: "Ask what they remember first"
  - Flashcard: "Generate 3-5 flashcards"

**Step 8: LLM Generation**
```
Prompt → OpenAI GPT-4 → AI Response
```
- Call GPT-4 with temperature 0.7, max tokens 500
- Budget guard checks cost before API call
- Tracks token usage for billing

**Step 9: Post-Processing**
```
AI Response → Extract Follow-ups + Generate Flashcards
```
- Parse response for follow-up questions
- Generate flashcards from Q&A
- Calculate confidence score from chunk similarities

**Step 10: Cache and Return**
```
Response → Redis (TTL 1 hour) → User
```
- Store response in semantic cache
- Store in exact match cache
- Return to user with source citations

### 3. Flashcard Review Flow (Spaced Repetition)

**Step 1: Get Due Cards**
```
User → FastAPI → DynamoDB Query
```
- Query DynamoDB GSI: `user_id = X AND next_review_time <= NOW()`
- Returns cards due for review
- Sorted by next_review_time (oldest first)

**Step 2: Display Card**
```
FastAPI → React Frontend → User
```
- Show question side first
- User thinks about answer
- Click to reveal answer

**Step 3: User Rates Performance**
```
User selects quality (0-5):
0 = Complete blackout
1 = Incorrect, but recognized answer
2 = Incorrect, but easy to recall
3 = Correct, but difficult
4 = Correct, with hesitation
5 = Perfect recall
```

**Step 4: SM-2 Algorithm Calculation**
```
Current Card State + Quality Rating → New Schedule
```
- Update easiness factor: `EF' = EF + (0.1 - (5-q) * (0.08 + (5-q) * 0.02))`
- Minimum easiness factor: 1.3
- Calculate new interval:
  - If quality < 3: Reset to 1 day
  - If repetitions = 0: 1 day
  - If repetitions = 1: 6 days
  - If repetitions >= 2: `round(previous_interval * easiness_factor)`
- Adjust for response time (slow = reduce interval by 10%)

**Step 5: Update Card**
```
New Schedule → DynamoDB Update
```
- Update card with new interval, easiness factor, next review time
- Increment repetitions count (if quality >= 3)
- Record review in study session history

**Step 6: Next Card**
```
DynamoDB → Next Due Card → User
```
- Fetch next due card
- Repeat process

### 4. Google Drive Integration Flow

**Step 1: OAuth Authorization**
```
User → Google OAuth → Authorization Code
```
- User clicks "Connect Google Drive"
- Redirected to Google OAuth consent screen
- User authorizes access
- Google redirects back with authorization code

**Step 2: Token Exchange**
```
Authorization Code → Google API → Access + Refresh Tokens
```
- Exchange code for tokens
- Store tokens encrypted in PostgreSQL using AWS KMS
- Access token: 1 hour expiration
- Refresh token: Long-lived, used to get new access tokens

**Step 3: List Files**
```
User → FastAPI → Google Drive API → File List
```
- Use access token to list user's Drive files
- If token expired: Refresh automatically
- Display files in frontend

**Step 4: Import File**
```
User selects file → Download from Drive → Upload to S3 → Process
```
- Download file from Google Drive
- Upload to S3 (same as regular upload)
- Queue for processing
- Follow normal document processing flow

## Cost Protection System

### Budget Guard Service

**Purpose**: Prevent runaway API costs through hard-stop protections

**How It Works**:

1. **Token Estimation**
   - Before API call: Estimate token count (text length / 4)
   - Calculate estimated cost using pricing table

2. **Budget Checks** (3 levels)
   - Per-request limit: $1.00 (prevents single expensive call)
   - User daily limit: $50.00 (prevents user abuse)
   - Global monthly limit: $10,000 (protects entire application)

3. **Concurrency Limiting**
   - Max 20 concurrent AI requests
   - Uses Redis counter
   - Prevents resource exhaustion

4. **Kill Switches** (System Config)
   - `ai_api_enabled`: Master switch for all AI APIs
   - `llm_api_enabled`: GPT-4 calls only
   - `embedding_api_enabled`: Embedding generation only
   - Can disable instantly via database update

5. **Usage Logging**
   - Every API call logged to `api_usage` table
   - Tracks: tokens, cost, response time, status
   - Used for billing and analytics

### Automated Budget Shutdown

**Lambda Function** (runs every 5 minutes):
```
AWS Cost Explorer → Check Spending → Compare to Budget → Action
```

**Thresholds**:
- 92%: Warning alert (SNS notification)
- 95%: Disable all AI APIs (kill switches)
- 90%: Re-enable APIs (hysteresis prevents flapping)

**State Management**:
- Current state stored in SSM Parameter Store
- Prevents duplicate alerts
- Tracks state transitions

## Data Flow Architecture

### Request Flow Patterns

**Pattern 1: Synchronous (API Requests)**
```
User → Load Balancer → FastAPI → Database → Response
```
- Used for: Authentication, document listing, flashcard queries
- Latency: < 500ms
- Direct request-response

**Pattern 2: Asynchronous (Document Processing)**
```
User → FastAPI → SQS → Lambda → External APIs → Database
```
- Used for: Document processing (OCR, embeddings)
- Latency: 30-120 seconds
- Decoupled, scalable

**Pattern 3: Cached (Study Queries)**
```
User → FastAPI → Redis (cache hit) → Response
OR
User → FastAPI → Redis (miss) → Vector Search → LLM → Cache → Response
```
- Used for: RAG queries
- Cache hit: < 2 seconds
- Cache miss: < 5 seconds

## Security Architecture

### Authentication
- **JWT tokens**: Access (1 hour) + Refresh (30 days)
- **Password hashing**: bcrypt with 12 rounds
- **MFA**: Optional for premium users

### Data Isolation
- **Database**: All queries filtered by user_id
- **S3**: Path structure `/user_id/document_id/filename`
- **Cache**: Keys include user_id
- **Vector search**: WHERE clause filters by user_id

### Encryption
- **At rest**: S3 (SSE-S3), Aurora (KMS), DynamoDB (KMS)
- **In transit**: TLS 1.3 for all communications
- **Secrets**: AWS Secrets Manager with automatic rotation

### Input Validation
- **SQL injection**: Parameterized queries, ORM
- **XSS**: Input sanitization, output encoding
- **File uploads**: Type whitelist, size limits, virus scanning

### Rate Limiting
- **Per user**: 100 requests/minute
- **Per IP**: 1000 requests/minute
- **Uploads**: 10 per hour
- **Implementation**: Redis sliding window

## Performance Optimizations

### Caching Strategy
1. **Exact Match Cache**: Hash of query text → response
2. **Semantic Cache**: Query embedding → similar queries (0.95 threshold)
3. **Target**: 40% cache hit rate
4. **TTL**: 1 hour
5. **Eviction**: LRU policy

### Database Optimization
1. **Connection Pooling**: 20 connections, PgBouncer
2. **Read Replicas**: 2 replicas for query load
3. **Partitioning**: Chunks table partitioned by user_id (16 partitions)
4. **Indexes**:
   - pgvector IVFFlat index on embeddings
   - B-tree indexes on user_id, created_at
   - Composite indexes for common queries

### Batch Processing
1. **Embeddings**: 100 chunks per API call
2. **SQS**: 10 messages per Lambda invocation
3. **Database inserts**: Bulk insert chunks

### Horizontal Scaling
1. **Lambda**: Auto-scales to 100 concurrent executions
2. **ECS**: Auto-scaling based on CPU/memory
3. **Aurora**: Read replicas for query distribution
4. **Redis**: Cluster mode with 3 shards

## Monitoring and Observability

### Metrics Tracked
- **Latency**: P50, P95, P99 for all endpoints
- **Cache hit rate**: Target 40%
- **Processing success rate**: Target 95%
- **Vector search recall@10**: Target 85%
- **Flashcard retention**: Target 80% after 30 days

### Alerts
- API latency P95 > 5 seconds
- Error rate > 1%
- Cache hit rate < 30%
- Database connection pool > 80%
- Lambda concurrent executions > 80
- Budget usage > 92%

### Logging
- **Application logs**: CloudWatch Logs
- **Audit logs**: PostgreSQL (7-year retention)
- **API usage**: PostgreSQL (1-year retention)
- **Security events**: Authentication attempts, uploads, deletions

## Deployment Architecture

### Environments
1. **Development**: LocalStack for AWS services, Docker Compose
2. **Staging**: Separate AWS account, mirrors production
3. **Production**: Multi-AZ deployment, auto-scaling

### CI/CD Pipeline
1. **Code push** → GitHub
2. **Tests run** → pytest, integration tests
3. **Build Docker image** → ECR
4. **Deploy to staging** → Terraform apply
5. **Smoke tests** → Automated validation
6. **Deploy to production** → Blue-green deployment
7. **Monitor** → CloudWatch alarms

### Infrastructure as Code
- **Terraform**: All AWS resources
- **Version controlled**: Git repository
- **State management**: S3 backend with locking

## Cost Structure

### Per-User Costs (Medium Usage)
- **Embeddings**: $0.50/month (5 documents, 200 chunks each)
- **LLM queries**: $15/month (300 queries, 40% cache hit)
- **OCR**: $0.15/month (100 pages)
- **Storage**: $0.02/month (1GB)
- **Infrastructure**: $14.33/month (amortized)
- **Total**: ~$30/user/month

### Cost Optimization Strategies
1. **Semantic caching**: 40% reduction in LLM costs
2. **Batch processing**: 10x reduction in API calls
3. **S3 Intelligent-Tiering**: Automatic cost optimization
4. **Reserved capacity**: 30% savings on predictable workload

## Scalability Targets

- **Users**: 100,000 concurrent
- **Documents**: 10 million total
- **Chunks**: 500 million with embeddings
- **Queries**: 1,000 per second peak
- **Flashcard reviews**: 5,000 per second peak

## Key Algorithms

### SM-2 Spaced Repetition
- Adjusts review intervals based on performance
- Easiness factor: 1.3 to 2.5+
- Intervals: 1 day → 6 days → exponential growth
- Resets on incorrect answers

### Vector Similarity Search
- Cosine similarity: `1 - (embedding <=> query_embedding)`
- pgvector IVFFlat or HNSW index
- Threshold: 0.7 for relevance
- Top-K retrieval: 10 chunks

### Text Chunking
- Fixed size: 500 tokens with 50 token overlap
- Ensures context preservation
- Metadata: position, page number

This comprehensive overview covers what the application does, all the technologies it uses, and how those technologies work together to create an AI-powered study platform.
