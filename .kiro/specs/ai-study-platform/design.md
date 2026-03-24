# Design Document: AI Study Platform

## Overview

The AI Study Platform is a comprehensive learning system that transforms passive note-taking into active learning through evidence-based pedagogical techniques. The platform ingests multimodal study materials (typed notes, handwritten notes, PDFs, lecture audio) through a scalable asynchronous pipeline, processes them into a structured knowledge base using embeddings and vector search, and delivers personalized learning experiences through Socratic questioning, active recall, and spaced repetition. The system architecture emphasizes scalability through event-driven processing, cost optimization via semantic caching, and educational effectiveness through adaptive learning algorithms. This design addresses the critical gap in existing AI study tools by moving beyond simple chatbot Q&A to implement proven learning science principles that improve long-term retention and deep understanding.

## Architecture

The system follows a microservices architecture with clear separation between synchronous user-facing APIs and asynchronous background processing. The frontend React application communicates with a FastAPI gateway that orchestrates document ingestion, study sessions, and subscription management. Document processing flows through an event-driven pipeline (SQS → Lambda) to enable horizontal scaling and fault tolerance. The knowledge base leverages Aurora Postgres with pgvector for efficient similarity search, while Redis provides semantic caching to reduce LLM costs. DynamoDB with TTL manages the spaced repetition scheduler for automatic flashcard scheduling without polling overhead.

```mermaid
graph TD
    A[React Frontend] --> B[FastAPI Gateway]
    B --> C[Document Upload API]
    B --> D[Study Session API]
    B --> E[Subscription API]

    C --> F[S3 Raw Storage]
    C --> G[SQS Ingestion Queue]

    G --> H[Lambda Worker Pool]
    H --> I[AWS Textract OCR]
    H --> J[AWS Transcribe Speech2Text]
    H --> K[Embedding Service]

    K --> L[Aurora Postgres + pgvector]

    D --> M[Redis Semantic Cache]
    D --> N[RAG Query Engine]
    N --> L
    N --> O[LLM Service]

    D --> P[DynamoDB Spaced Repetition]

    B --> Q[Google Drive API]

    style A fill:#e1f5ff
    style B fill:#fff4e1
    style L fill:#e8f5e9
    style M fill:#fce4ec
    style P fill:#f3e5f5
```


## Sequence Diagrams

### Document Upload and Processing Flow

```mermaid
sequenceDiagram
    participant U as User
    participant R as React App
    participant F as FastAPI
    participant S3 as S3 Storage
    participant SQS as SQS Queue
    participant L as Lambda Worker
    participant T as Textract/Transcribe
    participant E as Embedding Service
    participant DB as Aurora Postgres

    U->>R: Upload document
    R->>F: POST /upload (file)
    F->>S3: Store raw file
    S3-->>F: S3 URI
    F->>DB: Create document record
    F->>SQS: Push processing message
    F-->>R: Upload accepted (202)
    R-->>U: Processing started

    SQS->>L: Trigger worker
    L->>S3: Fetch document
    L->>T: Extract text (OCR/Speech2Text)
    T-->>L: Extracted text
    L->>L: Chunk text
    L->>E: Generate embeddings
    E-->>L: Embedding vectors
    L->>DB: Store chunks + embeddings
    L->>DB: Update document status
```

### Study Session Query Flow

```mermaid
sequenceDiagram
    participant U as User
    participant R as React App
    participant F as FastAPI
    participant C as Redis Cache
    participant RAG as RAG Engine
    participant V as Vector DB
    participant LLM as LLM Service

    U->>R: Ask question
    R->>F: POST /study/query
    F->>F: Generate query embedding
    F->>C: Check semantic cache

    alt Cache Hit
        C-->>F: Cached response
        F-->>R: Return answer
    else Cache Miss
        F->>RAG: Execute RAG pipeline
        RAG->>V: Vector similarity search
        V-->>RAG: Top K chunks
        RAG->>RAG: Construct prompt
        RAG->>LLM: Generate response
        LLM-->>RAG: AI response
        RAG-->>F: Final answer
        F->>C: Cache response
        F-->>R: Return answer
    end

    R-->>U: Display answer
```

### Spaced Repetition Review Flow

```mermaid
sequenceDiagram
    participant U as User
    participant R as React App
    participant F as FastAPI
    participant D as DynamoDB
    participant A as SM-2 Algorithm

    U->>R: Open flashcards
    R->>F: GET /flashcards/due
    F->>D: Query cards (next_review <= now)
    D-->>F: Due flashcards
    F-->>R: Return cards
    R-->>U: Display flashcard

    U->>R: Submit answer (quality)
    R->>F: POST /review/answer
    F->>A: Calculate next interval
    A-->>F: New interval + difficulty
    F->>D: Update card (next_review, interval)
    D-->>F: Success
    F-->>R: Next card
```


## Components and Interfaces

### Component 1: Document Upload API

**Purpose**: Handle multimodal document uploads, validate files, store in S3, and trigger asynchronous processing pipeline

**Interface**:
```pascal
INTERFACE DocumentUploadAPI
  uploadDocument(file: File, userId: UUID, metadata: DocumentMetadata): UploadResponse
  uploadAudio(audioFile: AudioFile, userId: UUID, metadata: AudioMetadata): UploadResponse
  getDocumentStatus(documentId: UUID, userId: UUID): DocumentStatus
  listDocuments(userId: UUID, pagination: PaginationParams): DocumentList
  deleteDocument(documentId: UUID, userId: UUID): DeleteResponse
END INTERFACE

STRUCTURE DocumentMetadata
  title: String
  fileType: FileType
  uploadedAt: Timestamp
END STRUCTURE

STRUCTURE UploadResponse
  documentId: UUID
  status: ProcessingStatus
  s3Uri: String
  estimatedProcessingTime: Integer
END STRUCTURE

ENUMERATION ProcessingStatus
  ACCEPTED
  PROCESSING
  COMPLETED
  FAILED
END ENUMERATION
```

**Responsibilities**:
- Validate file types and sizes (max 50MB for free tier, 500MB for paid)
- Generate signed S3 upload URLs for direct client uploads
- Create document records in database with PENDING status
- Push processing messages to SQS queue with idempotency keys
- Handle storage quota enforcement based on subscription tier
- Provide real-time processing status updates

### Component 2: Ingestion Worker (Lambda)

**Purpose**: Process uploaded documents through OCR, speech-to-text, chunking, and embedding generation pipeline

**Interface**:
```pascal
INTERFACE IngestionWorker
  processDocument(message: SQSMessage): ProcessingResult
  extractText(s3Uri: String, fileType: FileType): ExtractedText
  chunkText(text: String, strategy: ChunkingStrategy): Chunk[]
  generateEmbeddings(chunks: Chunk[]): EmbeddedChunk[]
  storeChunks(chunks: EmbeddedChunk[], documentId: UUID): StorageResult
END INTERFACE

STRUCTURE SQSMessage
  documentId: UUID
  userId: UUID
  s3Uri: String
  fileType: FileType
  processingId: UUID
END STRUCTURE

STRUCTURE Chunk
  content: String
  chunkIndex: Integer
  metadata: ChunkMetadata
END STRUCTURE

STRUCTURE EmbeddedChunk
  content: String
  embedding: Vector[1536]
  chunkIndex: Integer
  metadata: ChunkMetadata
END STRUCTURE

ENUMERATION ChunkingStrategy
  FIXED_SIZE
  SLIDING_WINDOW
  SEMANTIC_PARAGRAPH
END ENUMERATION
```

**Responsibilities**:
- Check idempotency using processingId in Redis/DynamoDB
- Route to appropriate extraction service (Textract for images/PDFs, Transcribe for audio)
- Apply configurable chunking strategy with overlap
- Generate embeddings using OpenAI/Cohere embedding models
- Store chunks and embeddings in Aurora Postgres with pgvector
- Update document status and emit processing metrics
- Handle retries with exponential backoff for transient failures


### Component 3: RAG Query Engine

**Purpose**: Execute retrieval-augmented generation pipeline with semantic caching and context-aware prompt construction

**Interface**:
```pascal
INTERFACE RAGQueryEngine
  query(question: String, userId: UUID, sessionContext: SessionContext): RAGResponse
  retrieveRelevantChunks(queryEmbedding: Vector[1536], userId: UUID, topK: Integer): Chunk[]
  constructPrompt(question: String, chunks: Chunk[], mode: TutoringMode): Prompt
  generateResponse(prompt: Prompt): LLMResponse
  cacheResponse(queryEmbedding: Vector[1536], response: RAGResponse): CacheResult
END INTERFACE

STRUCTURE SessionContext
  previousQuestions: String[]
  learningGoals: String[]
  difficultyLevel: DifficultyLevel
END STRUCTURE

STRUCTURE RAGResponse
  answer: String
  sourceChunks: ChunkReference[]
  followUpQuestions: String[]
  generatedFlashcards: Flashcard[]
  confidence: Float
END STRUCTURE

ENUMERATION TutoringMode
  SOCRATIC_QUESTIONING
  DIRECT_EXPLANATION
  ACTIVE_RECALL
  FLASHCARD_GENERATION
END ENUMERATION

ENUMERATION DifficultyLevel
  BEGINNER
  INTERMEDIATE
  ADVANCED
END ENUMERATION
```

**Responsibilities**:
- Generate query embeddings using same model as document embeddings
- Check Redis semantic cache using cosine similarity threshold (>0.95)
- Execute pgvector similarity search with user-scoped filtering
- Rank and rerank chunks using cross-encoder for relevance
- Construct prompts based on tutoring mode (Socratic vs. explanatory)
- Call LLM service with temperature and token limits
- Extract follow-up questions and generate flashcards from responses
- Cache responses with TTL and similarity-based invalidation

### Component 4: Spaced Repetition Scheduler

**Purpose**: Manage flashcard review scheduling using modified SM-2 algorithm with DynamoDB TTL for automatic expiration

**Interface**:
```pascal
INTERFACE SpacedRepetitionScheduler
  getDueCards(userId: UUID, limit: Integer): Flashcard[]
  submitReview(cardId: UUID, userId: UUID, quality: ReviewQuality): UpdatedCard
  calculateNextInterval(card: Flashcard, quality: ReviewQuality): ScheduleUpdate
  createFlashcard(userId: UUID, question: String, answer: String, sourceChunkId: UUID): Flashcard
  getRetentionStats(userId: UUID): RetentionStatistics
END INTERFACE

STRUCTURE Flashcard
  cardId: UUID
  userId: UUID
  question: String
  answer: String
  sourceChunkId: UUID
  easinessFactor: Float
  interval: Integer
  repetitions: Integer
  nextReviewTime: Timestamp
  createdAt: Timestamp
END STRUCTURE

STRUCTURE ReviewQuality
  rating: Integer
  responseTime: Integer
  selfAssessment: QualityRating
END STRUCTURE

ENUMERATION QualityRating
  COMPLETE_BLACKOUT
  INCORRECT_REMEMBERED
  INCORRECT_EASY_RECALL
  CORRECT_DIFFICULT
  CORRECT_HESITATION
  PERFECT_RECALL
END ENUMERATION

STRUCTURE ScheduleUpdate
  newInterval: Integer
  newEasinessFactor: Float
  nextReviewTime: Timestamp
END STRUCTURE
```

**Responsibilities**:
- Query DynamoDB with GSI on (userId, nextReviewTime) for due cards
- Implement modified SM-2 algorithm with quality-based interval adjustment
- Update card difficulty (easiness factor) based on review performance
- Set DynamoDB TTL for automatic card expiration (optional feature)
- Track retention metrics (cards reviewed, accuracy rate, streak)
- Generate optimal review schedules balancing retention and workload
- Support bulk card creation from RAG-generated flashcards


### Component 5: Semantic Cache Manager

**Purpose**: Reduce LLM costs and latency by caching semantically similar queries with vector-based similarity matching

**Interface**:
```pascal
INTERFACE SemanticCacheManager
  checkCache(queryEmbedding: Vector[1536], userId: UUID, threshold: Float): CacheResult
  storeCache(queryEmbedding: Vector[1536], response: RAGResponse, userId: UUID, ttl: Integer): CacheEntry
  invalidateCache(userId: UUID, documentId: UUID): InvalidationResult
  getCacheStats(userId: UUID): CacheStatistics
END INTERFACE

STRUCTURE CacheResult
  VARIANT Hit(response: RAGResponse, similarity: Float)
  VARIANT Miss
END STRUCTURE

STRUCTURE CacheEntry
  cacheKey: String
  queryEmbedding: Vector[1536]
  response: RAGResponse
  userId: UUID
  createdAt: Timestamp
  hitCount: Integer
END STRUCTURE

STRUCTURE CacheStatistics
  hitRate: Float
  avgLatencySaved: Integer
  costSaved: Float
  totalQueries: Integer
END STRUCTURE
```

**Responsibilities**:
- Store query embeddings and responses in Redis with vector similarity support
- Compute cosine similarity between incoming query and cached queries
- Return cached response if similarity exceeds threshold (default 0.95)
- Implement LRU eviction policy with TTL (default 1 hour)
- Invalidate cache entries when user uploads new documents
- Track cache hit rate and cost savings metrics
- Support user-scoped caching to prevent data leakage

### Component 6: Google Drive Integration

**Purpose**: Enable users to import study materials directly from Google Drive with OAuth authentication

**Interface**:
```pascal
INTERFACE GoogleDriveIntegration
  initiateOAuth(userId: UUID, redirectUri: String): OAuthUrl
  handleCallback(code: String, state: String): AuthResult
  listDriveFiles(userId: UUID, folderId: String): DriveFileList
  importFile(userId: UUID, driveFileId: String): ImportResult
  syncFolder(userId: UUID, folderId: String, syncMode: SyncMode): SyncResult
END INTERFACE

STRUCTURE OAuthUrl
  authorizationUrl: String
  state: String
END STRUCTURE

STRUCTURE AuthResult
  accessToken: String
  refreshToken: String
  expiresAt: Timestamp
END STRUCTURE

STRUCTURE DriveFileList
  files: DriveFile[]
  nextPageToken: String
END STRUCTURE

STRUCTURE DriveFile
  fileId: String
  name: String
  mimeType: String
  size: Integer
  modifiedTime: Timestamp
END STRUCTURE

ENUMERATION SyncMode
  ONE_TIME_IMPORT
  CONTINUOUS_SYNC
END ENUMERATION
```

**Responsibilities**:
- Implement OAuth 2.0 flow with Google Drive API
- Store encrypted access and refresh tokens in database
- List user's Google Drive files with pagination
- Download selected files and route to ingestion pipeline
- Support continuous sync with webhook notifications
- Handle token refresh and expiration
- Enforce storage quotas for imported files


## Data Models

### Model 1: User

```pascal
STRUCTURE User
  userId: UUID
  email: String
  passwordHash: String
  subscriptionTier: SubscriptionTier
  storageUsed: Integer
  storageLimit: Integer
  createdAt: Timestamp
  lastLoginAt: Timestamp
END STRUCTURE

ENUMERATION SubscriptionTier
  FREE
  PREMIUM
  ENTERPRISE
END ENUMERATION
```

**Validation Rules**:
- email must be valid email format and unique
- passwordHash must be bcrypt hashed with minimum 12 rounds
- storageUsed must be non-negative and <= storageLimit
- storageLimit determined by subscriptionTier (FREE: 100MB, PREMIUM: 10GB, ENTERPRISE: unlimited)

### Model 2: Document

```pascal
STRUCTURE Document
  documentId: UUID
  userId: UUID
  title: String
  fileType: FileType
  s3Uri: String
  fileSize: Integer
  processingStatus: ProcessingStatus
  chunkingStrategy: ChunkingStrategy
  totalChunks: Integer
  createdAt: Timestamp
  processedAt: Timestamp
  errorMessage: String
END STRUCTURE

ENUMERATION FileType
  PDF
  IMAGE
  AUDIO
  TEXT
  DOCX
END ENUMERATION
```

**Validation Rules**:
- title must be non-empty and max 255 characters
- fileSize must be positive and within tier limits
- s3Uri must be valid S3 URI format
- processingStatus transitions: PENDING → PROCESSING → COMPLETED/FAILED
- errorMessage only populated when processingStatus = FAILED
- totalChunks must be non-negative

### Model 3: Chunk

```pascal
STRUCTURE Chunk
  chunkId: UUID
  documentId: UUID
  userId: UUID
  content: String
  embedding: Vector[1536]
  chunkIndex: Integer
  tokenCount: Integer
  metadata: ChunkMetadata
  createdAt: Timestamp
END STRUCTURE

STRUCTURE ChunkMetadata
  startPosition: Integer
  endPosition: Integer
  pageNumber: Integer
  sectionTitle: String
END STRUCTURE
```

**Validation Rules**:
- content must be non-empty and max 2000 characters
- embedding must be 1536-dimensional vector (OpenAI ada-002 format)
- chunkIndex must be non-negative and unique within document
- tokenCount must match actual token count of content
- userId must match document's userId for data isolation

### Model 4: StudySession

```pascal
STRUCTURE StudySession
  sessionId: UUID
  userId: UUID
  startTime: Timestamp
  endTime: Timestamp
  questionsAsked: Integer
  flashcardsReviewed: Integer
  averageConfidence: Float
  topicsDiscussed: String[]
END STRUCTURE
```

**Validation Rules**:
- startTime must be before endTime
- questionsAsked and flashcardsReviewed must be non-negative
- averageConfidence must be between 0.0 and 1.0
- topicsDiscussed extracted from query content using NLP


## Algorithmic Pseudocode

### Main Document Processing Algorithm

```pascal
ALGORITHM processDocument(message: SQSMessage)
INPUT: message containing documentId, userId, s3Uri, fileType, processingId
OUTPUT: processingResult indicating success or failure

PRECONDITIONS:
  - message.documentId exists in database
  - message.s3Uri points to valid S3 object
  - message.processingId is unique UUID

POSTCONDITIONS:
  - Document status updated to COMPLETED or FAILED
  - All chunks stored in database with embeddings
  - Processing metrics recorded

BEGIN
  // Step 1: Check idempotency
  IF checkProcessingId(message.processingId) = ALREADY_PROCESSED THEN
    RETURN Success("Already processed")
  END IF

  markProcessingId(message.processingId, IN_PROGRESS)
  updateDocumentStatus(message.documentId, PROCESSING)

  TRY
    // Step 2: Extract text based on file type
    extractedText ← extractText(message.s3Uri, message.fileType)

    IF extractedText.length = 0 THEN
      THROW Error("No text extracted from document")
    END IF

    // Step 3: Chunk text using configured strategy
    chunkingStrategy ← getChunkingStrategy(message.userId)
    chunks ← chunkText(extractedText, chunkingStrategy)

    ASSERT chunks.length > 0

    // Step 4: Generate embeddings in batches
    batchSize ← 100
    embeddedChunks ← []

    FOR i ← 0 TO chunks.length BY batchSize DO
      ASSERT allChunksValid(embeddedChunks)

      batch ← chunks[i : min(i + batchSize, chunks.length)]
      batchEmbeddings ← generateEmbeddings(batch)
      embeddedChunks.append(batchEmbeddings)
    END FOR

    // Step 5: Store chunks in database
    storeChunks(embeddedChunks, message.documentId, message.userId)

    // Step 6: Update document status
    updateDocumentStatus(message.documentId, COMPLETED)
    updateDocumentMetadata(message.documentId, {
      totalChunks: chunks.length,
      processedAt: now()
    })

    markProcessingId(message.processingId, COMPLETED)

    RETURN Success("Document processed successfully")

  CATCH error
    updateDocumentStatus(message.documentId, FAILED)
    updateDocumentMetadata(message.documentId, {
      errorMessage: error.message
    })
    markProcessingId(message.processingId, FAILED)

    RETURN Failure(error.message)
  END TRY
END

LOOP INVARIANTS:
  - All processed chunks have valid embeddings
  - Processing state remains consistent throughout iteration
  - Document status accurately reflects current processing stage
```

### Text Extraction Algorithm

```pascal
ALGORITHM extractText(s3Uri: String, fileType: FileType)
INPUT: s3Uri pointing to document, fileType indicating document type
OUTPUT: extractedText as String

PRECONDITIONS:
  - s3Uri is valid and accessible
  - fileType is supported (PDF, IMAGE, AUDIO, TEXT, DOCX)

POSTCONDITIONS:
  - Returns non-empty text if extraction successful
  - Returns empty string if no text found
  - Throws error if extraction fails

BEGIN
  // Download file from S3
  fileContent ← s3Client.download(s3Uri)

  // Route to appropriate extraction service
  IF fileType = PDF OR fileType = IMAGE THEN
    // Use AWS Textract for OCR
    textractResponse ← textractClient.analyzeDocument(fileContent)
    extractedText ← parseTextractResponse(textractResponse)

  ELSE IF fileType = AUDIO THEN
    // Use AWS Transcribe for speech-to-text
    transcribeJob ← transcribeClient.startTranscription(fileContent)

    // Poll for completion (with timeout)
    WHILE transcribeJob.status = IN_PROGRESS AND elapsed < 300 DO
      WAIT 5 seconds
      transcribeJob ← transcribeClient.getJob(transcribeJob.jobId)
    END WHILE

    IF transcribeJob.status = COMPLETED THEN
      extractedText ← transcribeJob.transcript
    ELSE
      THROW Error("Transcription timeout or failed")
    END IF

  ELSE IF fileType = TEXT THEN
    extractedText ← fileContent.decode("utf-8")

  ELSE IF fileType = DOCX THEN
    extractedText ← docxParser.extractText(fileContent)

  ELSE
    THROW Error("Unsupported file type")
  END IF

  RETURN extractedText
END
```


### Text Chunking Algorithm

```pascal
ALGORITHM chunkText(text: String, strategy: ChunkingStrategy)
INPUT: text to chunk, strategy indicating chunking method
OUTPUT: array of Chunk objects

PRECONDITIONS:
  - text is non-empty
  - strategy is valid ChunkingStrategy value

POSTCONDITIONS:
  - Returns array of chunks with non-empty content
  - Chunks maintain sequential order
  - Total content coverage equals original text

BEGIN
  chunks ← []

  IF strategy = FIXED_SIZE THEN
    chunkSize ← 500  // tokens
    overlap ← 50     // tokens

    tokens ← tokenize(text)
    position ← 0
    chunkIndex ← 0

    WHILE position < tokens.length DO
      ASSERT allChunksValid(chunks)

      endPosition ← min(position + chunkSize, tokens.length)
      chunkTokens ← tokens[position : endPosition]
      chunkContent ← detokenize(chunkTokens)

      chunk ← Chunk{
        content: chunkContent,
        chunkIndex: chunkIndex,
        metadata: {
          startPosition: position,
          endPosition: endPosition
        }
      }

      chunks.append(chunk)
      position ← position + chunkSize - overlap
      chunkIndex ← chunkIndex + 1
    END WHILE

  ELSE IF strategy = SLIDING_WINDOW THEN
    windowSize ← 400
    stride ← 200

    tokens ← tokenize(text)
    position ← 0
    chunkIndex ← 0

    WHILE position + windowSize <= tokens.length DO
      ASSERT allChunksValid(chunks)

      chunkTokens ← tokens[position : position + windowSize]
      chunkContent ← detokenize(chunkTokens)

      chunk ← Chunk{
        content: chunkContent,
        chunkIndex: chunkIndex,
        metadata: {
          startPosition: position,
          endPosition: position + windowSize
        }
      }

      chunks.append(chunk)
      position ← position + stride
      chunkIndex ← chunkIndex + 1
    END WHILE

  ELSE IF strategy = SEMANTIC_PARAGRAPH THEN
    paragraphs ← splitByParagraph(text)
    chunkIndex ← 0

    FOR each paragraph IN paragraphs DO
      ASSERT allChunksValid(chunks)

      IF paragraph.length > 0 THEN
        chunk ← Chunk{
          content: paragraph,
          chunkIndex: chunkIndex,
          metadata: {
            sectionTitle: extractSectionTitle(paragraph)
          }
        }

        chunks.append(chunk)
        chunkIndex ← chunkIndex + 1
      END IF
    END FOR
  END IF

  RETURN chunks
END

LOOP INVARIANTS:
  - All chunks have non-empty content
  - Chunk indices are sequential starting from 0
  - No duplicate chunks in array
```

### RAG Query Processing Algorithm

```pascal
ALGORITHM processRAGQuery(question: String, userId: UUID, sessionContext: SessionContext)
INPUT: user question, userId for scoping, sessionContext for personalization
OUTPUT: RAGResponse with answer and metadata

PRECONDITIONS:
  - question is non-empty
  - userId exists in database
  - User has at least one processed document

POSTCONDITIONS:
  - Returns answer based on user's documents
  - Source chunks are relevant to question
  - Response cached for future queries

BEGIN
  // Step 1: Generate query embedding
  queryEmbedding ← generateEmbedding(question)

  // Step 2: Check semantic cache
  cacheResult ← checkSemanticCache(queryEmbedding, userId, threshold: 0.95)

  IF cacheResult IS Hit THEN
    recordCacheHit(userId)
    RETURN cacheResult.response
  END IF

  recordCacheMiss(userId)

  // Step 3: Retrieve relevant chunks using vector similarity
  relevantChunks ← vectorSearch(
    queryEmbedding: queryEmbedding,
    userId: userId,
    topK: 10,
    similarityThreshold: 0.7
  )

  IF relevantChunks.length = 0 THEN
    RETURN RAGResponse{
      answer: "I don't have enough information in your notes to answer this question.",
      sourceChunks: [],
      confidence: 0.0
    }
  END IF

  // Step 4: Rerank chunks using cross-encoder
  rerankedChunks ← rerank(relevantChunks, question, topK: 5)

  // Step 5: Construct prompt based on tutoring mode
  tutoringMode ← sessionContext.tutoringMode OR SOCRATIC_QUESTIONING
  prompt ← constructPrompt(question, rerankedChunks, tutoringMode)

  // Step 6: Generate response from LLM
  llmResponse ← callLLM(prompt, temperature: 0.7, maxTokens: 500)

  // Step 7: Extract follow-up questions and flashcards
  followUpQuestions ← extractFollowUpQuestions(llmResponse)
  flashcards ← generateFlashcards(question, llmResponse, rerankedChunks)

  // Step 8: Construct final response
  response ← RAGResponse{
    answer: llmResponse,
    sourceChunks: rerankedChunks,
    followUpQuestions: followUpQuestions,
    generatedFlashcards: flashcards,
    confidence: calculateConfidence(rerankedChunks)
  }

  // Step 9: Cache response
  cacheResponse(queryEmbedding, response, userId, ttl: 3600)

  RETURN response
END
```


### Spaced Repetition Scheduling Algorithm (Modified SM-2)

```pascal
ALGORITHM calculateNextInterval(card: Flashcard, quality: ReviewQuality)
INPUT: flashcard with current scheduling parameters, quality rating from review
OUTPUT: ScheduleUpdate with new interval and easiness factor

PRECONDITIONS:
  - card.easinessFactor >= 1.3
  - quality.rating is integer between 0 and 5
  - card.interval >= 0
  - card.repetitions >= 0

POSTCONDITIONS:
  - New easiness factor >= 1.3
  - New interval > 0
  - Next review time is in the future

BEGIN
  // Step 1: Update easiness factor based on quality
  newEF ← card.easinessFactor + (0.1 - (5 - quality.rating) * (0.08 + (5 - quality.rating) * 0.02))

  // Ensure easiness factor doesn't go below 1.3
  IF newEF < 1.3 THEN
    newEF ← 1.3
  END IF

  // Step 2: Calculate new interval based on quality
  IF quality.rating < 3 THEN
    // Incorrect response - reset interval
    newInterval ← 1
    newRepetitions ← 0
  ELSE
    // Correct response - increase interval
    IF card.repetitions = 0 THEN
      newInterval ← 1
    ELSE IF card.repetitions = 1 THEN
      newInterval ← 6
    ELSE
      newInterval ← round(card.interval * newEF)
    END IF

    newRepetitions ← card.repetitions + 1
  END IF

  // Step 3: Apply response time adjustment
  IF quality.responseTime > 30 THEN
    // Slow response - reduce interval slightly
    newInterval ← round(newInterval * 0.9)
  END IF

  // Ensure minimum interval of 1 day
  IF newInterval < 1 THEN
    newInterval ← 1
  END IF

  // Step 4: Calculate next review time
  nextReviewTime ← now() + (newInterval * 86400)  // Convert days to seconds

  RETURN ScheduleUpdate{
    newInterval: newInterval,
    newEasinessFactor: newEF,
    newRepetitions: newRepetitions,
    nextReviewTime: nextReviewTime
  }
END
```

### Semantic Cache Lookup Algorithm

```pascal
ALGORITHM checkSemanticCache(queryEmbedding: Vector[1536], userId: UUID, threshold: Float)
INPUT: query embedding vector, userId for scoping, similarity threshold
OUTPUT: CacheResult indicating hit or miss

PRECONDITIONS:
  - queryEmbedding is 1536-dimensional vector
  - threshold is between 0.0 and 1.0
  - userId exists in database

POSTCONDITIONS:
  - Returns Hit with cached response if similarity >= threshold
  - Returns Miss if no similar query found
  - Cache hit increments hit counter

BEGIN
  // Step 1: Get cached queries for user from Redis
  cacheKey ← "cache:" + userId
  cachedQueries ← redis.hgetall(cacheKey)

  IF cachedQueries.length = 0 THEN
    RETURN Miss
  END IF

  // Step 2: Find most similar cached query
  maxSimilarity ← 0.0
  bestMatch ← NULL

  FOR each cachedQuery IN cachedQueries DO
    cachedEmbedding ← deserializeVector(cachedQuery.embedding)
    similarity ← cosineSimilarity(queryEmbedding, cachedEmbedding)

    IF similarity > maxSimilarity THEN
      maxSimilarity ← similarity
      bestMatch ← cachedQuery
    END IF
  END FOR

  // Step 3: Check if best match exceeds threshold
  IF maxSimilarity >= threshold THEN
    // Cache hit - increment counter and return cached response
    redis.hincrby(cacheKey + ":" + bestMatch.id, "hitCount", 1)

    response ← deserializeResponse(bestMatch.response)

    RETURN Hit{
      response: response,
      similarity: maxSimilarity
    }
  ELSE
    RETURN Miss
  END IF
END
```


### Vector Similarity Search Algorithm

```pascal
ALGORITHM vectorSearch(queryEmbedding: Vector[1536], userId: UUID, topK: Integer, similarityThreshold: Float)
INPUT: query embedding, userId for filtering, topK results to return, minimum similarity threshold
OUTPUT: array of Chunk objects ranked by similarity

PRECONDITIONS:
  - queryEmbedding is 1536-dimensional vector
  - topK > 0
  - similarityThreshold is between 0.0 and 1.0
  - User has at least one document with chunks

POSTCONDITIONS:
  - Returns at most topK chunks
  - All returned chunks have similarity >= similarityThreshold
  - Chunks are sorted by similarity descending
  - All chunks belong to userId (data isolation)

BEGIN
  // Execute pgvector similarity search with user filtering
  query ← "
    SELECT
      chunk_id,
      document_id,
      content,
      embedding,
      chunk_index,
      1 - (embedding <=> $1) AS similarity
    FROM chunks
    WHERE user_id = $2
      AND 1 - (embedding <=> $1) >= $3
    ORDER BY embedding <=> $1
    LIMIT $4
  "

  results ← database.execute(query, [
    queryEmbedding,
    userId,
    similarityThreshold,
    topK
  ])

  chunks ← []

  FOR each result IN results DO
    chunk ← Chunk{
      chunkId: result.chunk_id,
      documentId: result.document_id,
      content: result.content,
      embedding: result.embedding,
      chunkIndex: result.chunk_index,
      similarity: result.similarity
    }

    chunks.append(chunk)
  END FOR

  RETURN chunks
END
```

### Prompt Construction Algorithm

```pascal
ALGORITHM constructPrompt(question: String, chunks: Chunk[], mode: TutoringMode)
INPUT: user question, relevant chunks, tutoring mode
OUTPUT: formatted prompt string for LLM

PRECONDITIONS:
  - question is non-empty
  - chunks array is non-empty
  - mode is valid TutoringMode value

POSTCONDITIONS:
  - Returns prompt with system instructions and context
  - Prompt includes all chunk content
  - Prompt format matches tutoring mode

BEGIN
  // Build context from chunks
  context ← ""

  FOR each chunk IN chunks DO
    context ← context + "Source " + chunk.chunkIndex + ":\n"
    context ← context + chunk.content + "\n\n"
  END FOR

  // Construct prompt based on tutoring mode
  IF mode = SOCRATIC_QUESTIONING THEN
    systemPrompt ← "You are a Socratic tutor. Instead of directly answering questions, guide the student to discover the answer through thoughtful questions. Use the provided context from their notes."

    prompt ← systemPrompt + "\n\n"
    prompt ← prompt + "Context from student's notes:\n" + context + "\n"
    prompt ← prompt + "Student's question: " + question + "\n\n"
    prompt ← prompt + "Respond with 2-3 guiding questions that help the student think through the answer."

  ELSE IF mode = DIRECT_EXPLANATION THEN
    systemPrompt ← "You are a helpful tutor. Provide clear, accurate explanations based on the student's notes. Cite specific sources when possible."

    prompt ← systemPrompt + "\n\n"
    prompt ← prompt + "Context from student's notes:\n" + context + "\n"
    prompt ← prompt + "Student's question: " + question + "\n\n"
    prompt ← prompt + "Provide a clear explanation based on the context above."

  ELSE IF mode = ACTIVE_RECALL THEN
    systemPrompt ← "You are a tutor focused on active recall. Ask the student to retrieve information from memory before providing hints."

    prompt ← systemPrompt + "\n\n"
    prompt ← prompt + "Context from student's notes:\n" + context + "\n"
    prompt ← prompt + "Student's question: " + question + "\n\n"
    prompt ← prompt + "First, ask what the student remembers. Then provide hints based on the context."

  ELSE IF mode = FLASHCARD_GENERATION THEN
    systemPrompt ← "Generate flashcards from the provided context. Each flashcard should have a clear question and concise answer."

    prompt ← systemPrompt + "\n\n"
    prompt ← prompt + "Context from student's notes:\n" + context + "\n"
    prompt ← prompt + "Generate 3-5 flashcards covering key concepts from this context."
  END IF

  RETURN prompt
END
```


## Key Functions with Formal Specifications

### Function 1: uploadDocument()

```pascal
FUNCTION uploadDocument(file: File, userId: UUID, metadata: DocumentMetadata): UploadResponse
```

**Preconditions:**
- `file` is non-null and size > 0
- `file.size` <= user's storage limit based on subscription tier
- `userId` exists in database and is authenticated
- `metadata.title` is non-empty string
- User has not exceeded document count limit for their tier

**Postconditions:**
- Returns UploadResponse with unique documentId
- File stored in S3 with URI format: s3://bucket/userId/documentId/filename
- Document record created in database with status = PENDING
- SQS message queued for processing with idempotency key
- User's storageUsed incremented by file.size
- Response status = 202 (Accepted)

**Loop Invariants:** N/A (no loops in function)

### Function 2: processDocument()

```pascal
FUNCTION processDocument(message: SQSMessage): ProcessingResult
```

**Preconditions:**
- `message.documentId` exists in database
- `message.s3Uri` points to accessible S3 object
- `message.processingId` is unique UUID not previously processed
- Document status is PENDING or PROCESSING

**Postconditions:**
- Document status updated to COMPLETED or FAILED
- If COMPLETED: all chunks stored with embeddings, totalChunks > 0
- If FAILED: errorMessage populated with failure reason
- Processing ID marked as completed in idempotency store
- Processing metrics recorded (duration, chunk count, cost)

**Loop Invariants:**
- During chunk processing: all previously processed chunks have valid embeddings
- During batch embedding: batch size <= 100 chunks
- All chunks maintain sequential chunkIndex values

### Function 3: query()

```pascal
FUNCTION query(question: String, userId: UUID, sessionContext: SessionContext): RAGResponse
```

**Preconditions:**
- `question` is non-empty string with length <= 1000 characters
- `userId` exists and has at least one processed document
- `sessionContext.tutoringMode` is valid TutoringMode value

**Postconditions:**
- Returns RAGResponse with non-empty answer
- If relevant chunks found: sourceChunks.length > 0 and confidence > 0
- If no relevant chunks: answer indicates insufficient information, confidence = 0
- Response cached in Redis with TTL = 3600 seconds
- Query logged for analytics and improvement

**Loop Invariants:**
- During chunk retrieval: all chunks belong to userId (data isolation)
- During similarity search: all returned chunks have similarity >= threshold

### Function 4: submitReview()

```pascal
FUNCTION submitReview(cardId: UUID, userId: UUID, quality: ReviewQuality): UpdatedCard
```

**Preconditions:**
- `cardId` exists in database and belongs to userId
- `quality.rating` is integer between 0 and 5 (inclusive)
- `quality.responseTime` is positive integer (seconds)
- Card's nextReviewTime <= current time (card is due)

**Postconditions:**
- Card's interval updated according to SM-2 algorithm
- Card's easinessFactor updated and >= 1.3
- Card's nextReviewTime set to future timestamp
- Card's repetitions incremented if quality >= 3, else reset to 0
- Review recorded in study session history
- User's retention statistics updated

**Loop Invariants:** N/A (no loops in function)

### Function 5: generateEmbeddings()

```pascal
FUNCTION generateEmbeddings(chunks: Chunk[]): EmbeddedChunk[]
```

**Preconditions:**
- `chunks` is non-empty array
- All chunks have non-empty content
- chunks.length <= 100 (batch size limit)
- Embedding service API is available

**Postconditions:**
- Returns array of same length as input chunks
- Each EmbeddedChunk has 1536-dimensional embedding vector
- Embedding vectors are normalized (L2 norm = 1)
- Order of chunks preserved in output
- API call cost recorded for billing

**Loop Invariants:**
- All processed chunks have valid embeddings
- Output array length equals number of processed chunks


## Example Usage

### Example 1: Document Upload and Processing

```pascal
// User uploads a PDF document
file ← selectFile("lecture_notes.pdf")
metadata ← DocumentMetadata{
  title: "Machine Learning Lecture 5",
  fileType: PDF,
  uploadedAt: now()
}

// Upload document
response ← uploadDocument(file, currentUserId, metadata)

// Response received immediately
DISPLAY "Upload accepted. Document ID: " + response.documentId
DISPLAY "Estimated processing time: " + response.estimatedProcessingTime + " seconds"

// Background processing happens asynchronously
// User can continue using the app

// Later, check processing status
status ← getDocumentStatus(response.documentId, currentUserId)

IF status.processingStatus = COMPLETED THEN
  DISPLAY "Document processed successfully!"
  DISPLAY "Total chunks created: " + status.totalChunks
ELSE IF status.processingStatus = FAILED THEN
  DISPLAY "Processing failed: " + status.errorMessage
END IF
```

### Example 2: Study Session with RAG Query

```pascal
// User starts a study session
sessionContext ← SessionContext{
  previousQuestions: [],
  learningGoals: ["Understand gradient descent"],
  difficultyLevel: INTERMEDIATE,
  tutoringMode: SOCRATIC_QUESTIONING
}

// User asks a question
question ← "How does gradient descent work?"

// Query the RAG system
response ← query(question, currentUserId, sessionContext)

// Display Socratic response
DISPLAY response.answer
// Example: "Great question! Let me guide you through this.
//          First, what do you think the 'gradient' represents in this context?"

// Display source references
FOR each chunk IN response.sourceChunks DO
  DISPLAY "Source: " + chunk.documentTitle + " (page " + chunk.pageNumber + ")"
END FOR

// Show follow-up questions
DISPLAY "You might also want to explore:"
FOR each followUp IN response.followUpQuestions DO
  DISPLAY "- " + followUp
END FOR

// Offer to create flashcards
IF response.generatedFlashcards.length > 0 THEN
  DISPLAY "I've generated " + response.generatedFlashcards.length + " flashcards from this topic."
  DISPLAY "Would you like to add them to your review deck?"
END IF
```

### Example 3: Spaced Repetition Review

```pascal
// User opens flashcard review
dueCards ← getDueCards(currentUserId, limit: 20)

IF dueCards.length = 0 THEN
  DISPLAY "No cards due for review! Check back later."
  RETURN
END IF

DISPLAY "You have " + dueCards.length + " cards to review today."

// Review each card
FOR each card IN dueCards DO
  DISPLAY "Question: " + card.question

  // User thinks about answer
  WAIT FOR user_input

  // Show answer
  DISPLAY "Answer: " + card.answer

  // User rates their recall
  DISPLAY "How well did you remember?"
  DISPLAY "0: Complete blackout"
  DISPLAY "1: Incorrect, but recognized answer"
  DISPLAY "2: Incorrect, but easy to recall"
  DISPLAY "3: Correct, but difficult"
  DISPLAY "4: Correct, with hesitation"
  DISPLAY "5: Perfect recall"

  quality ← getUserRating()
  responseTime ← getResponseTime()

  // Submit review
  reviewQuality ← ReviewQuality{
    rating: quality,
    responseTime: responseTime,
    selfAssessment: mapRatingToQuality(quality)
  }

  updatedCard ← submitReview(card.cardId, currentUserId, reviewQuality)

  // Show next review time
  IF quality >= 3 THEN
    DISPLAY "Great! You'll see this card again in " + updatedCard.interval + " days."
  ELSE
    DISPLAY "Let's review this again tomorrow."
  END IF
END FOR

// Show session summary
stats ← getRetentionStats(currentUserId)
DISPLAY "Session complete! Accuracy: " + stats.accuracyRate + "%"
```

### Example 4: Google Drive Integration

```pascal
// User initiates Google Drive connection
oauthUrl ← initiateOAuth(currentUserId, redirectUri: "https://app.com/oauth/callback")

// Redirect user to Google OAuth
REDIRECT_TO oauthUrl.authorizationUrl

// After user authorizes, handle callback
authResult ← handleCallback(code: oauthCode, state: oauthState)

IF authResult.success THEN
  DISPLAY "Google Drive connected successfully!"

  // List user's Drive files
  driveFiles ← listDriveFiles(currentUserId, folderId: "root")

  DISPLAY "Select files to import:"
  FOR each file IN driveFiles.files DO
    DISPLAY "[ ] " + file.name + " (" + formatSize(file.size) + ")"
  END FOR

  // User selects files
  selectedFiles ← getUserSelection()

  // Import each file
  FOR each fileId IN selectedFiles DO
    importResult ← importFile(currentUserId, fileId)

    IF importResult.success THEN
      DISPLAY "✓ Imported: " + importResult.fileName
    ELSE
      DISPLAY "✗ Failed: " + importResult.fileName + " - " + importResult.error
    END IF
  END FOR
ELSE
  DISPLAY "Failed to connect Google Drive: " + authResult.error
END IF
```


## Correctness Properties

### Universal Quantification Statements

**Property 1: Data Isolation**
```
∀ user₁, user₂ ∈ Users, chunk ∈ Chunks:
  (user₁ ≠ user₂) ⟹
  (query(question, user₁).sourceChunks ∩ {c | c.userId = user₂} = ∅)
```
No user can access another user's document chunks through any query operation.

**Property 2: Processing Idempotency**
```
∀ message ∈ SQSMessages, processingId ∈ ProcessingIds:
  (processDocument(message) ∧ message.processingId = processingId) ⟹
  (processDocument(message) with same processingId = NO_OP)
```
Processing the same document multiple times with the same processingId has no additional effect after the first successful processing.

**Property 3: Embedding Consistency**
```
∀ chunk ∈ Chunks:
  (chunk.embedding ≠ NULL) ⟹
  (dimension(chunk.embedding) = 1536 ∧ L2_norm(chunk.embedding) ≈ 1.0)
```
All stored embeddings are 1536-dimensional and normalized.

**Property 4: Spaced Repetition Monotonicity**
```
∀ card ∈ Flashcards, review ∈ Reviews:
  (review.quality ≥ 3) ⟹
  (card.nextReviewTime_after > card.nextReviewTime_before)
```
Successful reviews always schedule the next review in the future.

**Property 5: Storage Quota Enforcement**
```
∀ user ∈ Users:
  user.storageUsed ≤ user.storageLimit ∧
  (uploadDocument(file, user) succeeds ⟹
   user.storageUsed + file.size ≤ user.storageLimit)
```
Users cannot exceed their storage quota, and uploads are rejected if they would exceed the limit.

**Property 6: Cache Consistency**
```
∀ query₁, query₂ ∈ Queries:
  (cosineSimilarity(embed(query₁), embed(query₂)) ≥ 0.95) ⟹
  (cache(query₁) = cache(query₂))
```
Semantically similar queries return the same cached response.

**Property 7: Chunk Ordering**
```
∀ document ∈ Documents, chunks ∈ document.chunks:
  ∀ i, j: (i < j) ⟹ (chunks[i].chunkIndex < chunks[j].chunkIndex)
```
Chunks within a document maintain sequential ordering.

**Property 8: Review Quality Bounds**
```
∀ review ∈ Reviews:
  0 ≤ review.quality ≤ 5 ∧
  review.responseTime > 0
```
Review quality ratings are within valid range and response times are positive.

**Property 9: Easiness Factor Bounds**
```
∀ card ∈ Flashcards:
  card.easinessFactor ≥ 1.3 ∧
  (submitReview(card, quality) ⟹ card.easinessFactor_after ≥ 1.3)
```
Easiness factors never fall below the minimum threshold of 1.3.

**Property 10: Vector Search Relevance**
```
∀ query ∈ Queries, results ∈ vectorSearch(query):
  ∀ chunk ∈ results:
    cosineSimilarity(embed(query), chunk.embedding) ≥ similarityThreshold
```
All returned chunks meet the minimum similarity threshold.


## Error Handling

### Error Scenario 1: Document Processing Failure

**Condition**: OCR/transcription service fails or returns empty text
**Response**:
- Update document status to FAILED
- Store error message in document record
- Mark processing ID as failed in idempotency store
- Send notification to user (optional)
- Do not charge user for failed processing

**Recovery**:
- User can retry processing from UI
- System generates new processing ID for retry
- Failed document remains in storage for retry attempts
- After 3 failed attempts, suggest manual review or different file format

### Error Scenario 2: Storage Quota Exceeded

**Condition**: User attempts to upload file that would exceed storage limit
**Response**:
- Reject upload with 413 (Payload Too Large) status code
- Return error message: "Upload would exceed your storage limit. Current: X MB, Limit: Y MB, File: Z MB"
- Suggest upgrading subscription tier or deleting old documents

**Recovery**:
- User can delete existing documents to free space
- User can upgrade to higher tier
- System provides storage usage breakdown by document

### Error Scenario 3: Embedding Service Timeout

**Condition**: Embedding API call exceeds timeout (30 seconds) or rate limit
**Response**:
- Catch timeout exception in Lambda worker
- Implement exponential backoff retry (3 attempts)
- If all retries fail, mark batch as failed
- Store failed chunks for manual reprocessing

**Recovery**:
- Background job retries failed batches every 5 minutes
- Alert monitoring system if failure rate exceeds 5%
- Fallback to alternative embedding provider if primary fails consistently

### Error Scenario 4: Vector Search Returns No Results

**Condition**: User query has no chunks with similarity >= threshold
**Response**:
- Return RAGResponse with confidence = 0.0
- Provide helpful message: "I don't have enough information in your notes to answer this question. Try uploading more relevant documents or rephrasing your question."
- Suggest related topics from user's documents
- Log query for improving retrieval

**Recovery**:
- User can upload additional documents
- User can rephrase question
- System can lower similarity threshold for subsequent queries
- Suggest using direct search instead of semantic search

### Error Scenario 5: Cache Corruption

**Condition**: Redis cache entry is malformed or cannot be deserialized
**Response**:
- Log cache corruption error with entry key
- Delete corrupted cache entry
- Treat as cache miss and execute full RAG pipeline
- Return fresh response to user

**Recovery**:
- Monitor cache corruption rate
- If rate exceeds 1%, investigate Redis health
- Implement cache validation on write
- Add cache versioning for schema changes

### Error Scenario 6: Concurrent Document Processing

**Condition**: Same document queued for processing multiple times simultaneously
**Response**:
- First worker acquires lock using processing ID
- Subsequent workers detect existing processing ID
- Return early with "Already processing" status
- Do not duplicate work or charges

**Recovery**:
- Idempotency check prevents duplicate processing
- Lock expires after 10 minutes to handle worker crashes
- If lock expires, new worker can retry processing

### Error Scenario 7: Google Drive API Failure

**Condition**: Google Drive API returns error or token expires
**Response**:
- Catch API exception
- If token expired, attempt refresh using refresh token
- If refresh fails, notify user to reconnect Google Drive
- Return error with actionable message

**Recovery**:
- User re-authenticates with Google OAuth
- System stores new tokens
- Retry failed import operation
- Implement token refresh before expiration (proactive)

### Error Scenario 8: Database Connection Failure

**Condition**: Aurora Postgres connection pool exhausted or database unavailable
**Response**:
- Return 503 (Service Unavailable) to client
- Implement circuit breaker pattern
- Queue write operations for retry
- Serve cached responses when possible

**Recovery**:
- Connection pool auto-recovers when database available
- Circuit breaker reopens after health check passes
- Queued operations processed in order
- Alert on-call engineer if outage exceeds 5 minutes


## Testing Strategy

### Unit Testing Approach

**Scope**: Test individual functions and components in isolation

**Key Test Cases**:

1. **Document Upload Validation**
   - Test file size validation (within limits, exceeds limits)
   - Test file type validation (supported types, unsupported types)
   - Test storage quota enforcement (under limit, at limit, over limit)
   - Test metadata validation (valid title, empty title, special characters)

2. **Text Chunking**
   - Test fixed-size chunking (exact boundaries, overlap calculation)
   - Test sliding window chunking (stride calculation, window size)
   - Test semantic paragraph chunking (paragraph detection, empty paragraphs)
   - Test edge cases (empty text, single character, very long text)

3. **Embedding Generation**
   - Test batch processing (full batch, partial batch, single item)
   - Test vector normalization (L2 norm = 1.0)
   - Test dimension validation (1536 dimensions)
   - Mock API calls to avoid external dependencies

4. **Spaced Repetition Algorithm**
   - Test SM-2 calculations (quality 0-5, edge cases)
   - Test easiness factor bounds (minimum 1.3, updates)
   - Test interval calculations (first review, subsequent reviews, resets)
   - Test response time adjustments

5. **Semantic Cache**
   - Test cache hit (similarity >= threshold)
   - Test cache miss (similarity < threshold)
   - Test cache storage and retrieval
   - Test TTL expiration
   - Test similarity calculation accuracy

**Coverage Goals**:
- Minimum 80% code coverage
- 100% coverage for critical paths (authentication, data isolation, payment)
- All error handling paths tested

**Tools**: pytest (Python), Jest (TypeScript/React), moto (AWS mocking)

### Property-Based Testing Approach

**Property Test Library**: Hypothesis (Python), fast-check (TypeScript)

**Properties to Test**:

1. **Idempotency Property**
   ```python
   @given(message=sqs_message_strategy())
   def test_processing_idempotency(message):
       result1 = processDocument(message)
       result2 = processDocument(message)
       assert result1 == result2
       assert database.get_chunks_count(message.documentId) == result1.chunkCount
   ```

2. **Chunking Completeness**
   ```python
   @given(text=st.text(min_size=1, max_size=10000))
   def test_chunking_completeness(text):
       chunks = chunkText(text, strategy=FIXED_SIZE)
       reconstructed = "".join(chunk.content for chunk in chunks)
       assert all_content_covered(text, reconstructed)
   ```

3. **Vector Search Symmetry**
   ```python
   @given(query=st.text(min_size=1), threshold=st.floats(min_value=0.0, max_value=1.0))
   def test_vector_search_threshold(query, threshold):
       results = vectorSearch(embed(query), userId, topK=10, threshold=threshold)
       for chunk in results:
           assert cosineSimilarity(embed(query), chunk.embedding) >= threshold
   ```

4. **Spaced Repetition Monotonicity**
   ```python
   @given(card=flashcard_strategy(), quality=st.integers(min_value=3, max_value=5))
   def test_interval_increases(card, quality):
       update = calculateNextInterval(card, ReviewQuality(rating=quality))
       assert update.nextReviewTime > current_time()
   ```

5. **Storage Quota Invariant**
   ```python
   @given(user=user_strategy(), file=file_strategy())
   def test_storage_quota_enforcement(user, file):
       if user.storageUsed + file.size > user.storageLimit:
           with pytest.raises(StorageQuotaExceeded):
               uploadDocument(file, user.userId, metadata)
       else:
           result = uploadDocument(file, user.userId, metadata)
           assert result.success
   ```

### Integration Testing Approach

**Scope**: Test interactions between components and external services

**Key Integration Tests**:

1. **End-to-End Document Processing**
   - Upload document → SQS → Lambda → Textract → Embeddings → Database
   - Verify document status transitions
   - Verify chunks stored correctly
   - Verify embeddings generated and normalized

2. **RAG Query Pipeline**
   - User query → Embedding → Cache check → Vector search → LLM → Response
   - Test cache hit and miss paths
   - Test with various similarity thresholds
   - Verify source attribution

3. **Spaced Repetition Flow**
   - Create flashcard → Schedule review → Submit review → Update schedule
   - Test multiple review cycles
   - Verify interval progression
   - Test reset on incorrect answers

4. **Google Drive Integration**
   - OAuth flow → Token storage → File listing → File import → Processing
   - Test token refresh
   - Test error handling
   - Verify imported files processed correctly

**Test Environment**:
- LocalStack for AWS services (S3, SQS, Lambda)
- Docker containers for Aurora Postgres, Redis, DynamoDB
- Mock LLM API responses for deterministic testing
- Separate test database with sample data

**Tools**: pytest-integration, testcontainers, localstack


## Performance Considerations

### Latency Requirements

**Document Upload**:
- Target: < 500ms for upload acceptance (excluding actual file transfer)
- File transfer to S3 uses signed URLs for direct client upload
- Background processing latency: 30-120 seconds depending on file size

**RAG Query**:
- Target: < 2 seconds for cache hit
- Target: < 5 seconds for cache miss (full RAG pipeline)
- Vector search: < 500ms for top-10 retrieval
- LLM generation: 2-4 seconds depending on response length

**Flashcard Review**:
- Target: < 200ms for card retrieval
- Target: < 100ms for review submission
- DynamoDB single-digit millisecond latency

### Throughput Optimization

**Concurrent Processing**:
- Lambda worker pool scales to 100 concurrent executions
- SQS batch processing: 10 messages per invocation
- Embedding API: batch up to 100 chunks per request
- Database connection pooling: 20 connections per API instance

**Caching Strategy**:
- Redis semantic cache: 40% target hit rate
- Query embedding cache: 60% hit rate (exact matches)
- Document metadata cache: 90% hit rate
- User session cache: in-memory with 15-minute TTL

### Scalability Targets

**Users**: Support 100,000 concurrent users
**Documents**: 10 million documents across all users
**Chunks**: 500 million chunks in vector database
**Queries**: 1,000 queries per second peak load
**Reviews**: 5,000 flashcard reviews per second

### Database Optimization

**Aurora Postgres**:
- pgvector index: HNSW for approximate nearest neighbor search
- Partitioning: partition chunks table by userId for data isolation
- Read replicas: 2 replicas for query load distribution
- Connection pooling: PgBouncer with 1000 connection limit

**DynamoDB**:
- GSI on (userId, nextReviewTime) for efficient due card queries
- On-demand capacity mode for variable workload
- TTL enabled for automatic card expiration
- Point-in-time recovery enabled

**Redis**:
- Cluster mode with 3 shards for horizontal scaling
- Eviction policy: allkeys-lru for automatic cache management
- Persistence: RDB snapshots every 5 minutes
- Memory limit: 16GB per shard

### Cost Optimization

**Embedding Generation**:
- Batch processing reduces API calls by 10x
- Cache embeddings to avoid regeneration
- Use smaller embedding models for non-critical features
- Estimated cost: $0.0001 per chunk

**LLM Inference**:
- Semantic caching reduces calls by 40%
- Token limit enforcement (500 tokens max)
- Use cheaper models for simple queries
- Estimated cost: $0.002 per query (with caching)

**Storage**:
- S3 Intelligent-Tiering for automatic cost optimization
- Compress chunks before storage (gzip)
- Archive old documents to Glacier after 90 days
- Estimated cost: $0.023 per GB per month

**Lambda**:
- Right-size memory allocation (1024MB optimal)
- Minimize cold starts with provisioned concurrency
- Batch processing reduces invocation count
- Estimated cost: $0.0000166667 per GB-second

### Monitoring Metrics

**Key Performance Indicators**:
- P50, P95, P99 latency for all API endpoints
- Cache hit rate (target: 40% for semantic cache)
- Document processing success rate (target: 95%)
- Vector search recall@10 (target: 85%)
- Flashcard retention rate (target: 80% after 30 days)

**Alerting Thresholds**:
- API latency P95 > 5 seconds
- Error rate > 1%
- Cache hit rate < 30%
- Database connection pool > 80% utilization
- Lambda concurrent executions > 80 (approaching limit)


## Security Considerations

### Authentication and Authorization

**User Authentication**:
- OAuth 2.0 with JWT tokens (access token + refresh token)
- Access token expiration: 1 hour
- Refresh token expiration: 30 days
- Password hashing: bcrypt with 12 rounds minimum
- Multi-factor authentication (MFA) optional for premium users

**Authorization Model**:
- Role-based access control (RBAC): USER, PREMIUM_USER, ADMIN
- Resource-level permissions: users can only access their own documents
- API key authentication for programmatic access (premium feature)
- Rate limiting per user: 100 requests per minute

### Data Encryption

**Encryption at Rest**:
- S3 server-side encryption (SSE-S3) for document storage
- Aurora Postgres encryption using AWS KMS
- DynamoDB encryption at rest enabled
- Redis encryption at rest (if supported by provider)

**Encryption in Transit**:
- TLS 1.3 for all API communications
- HTTPS only (HTTP redirects to HTTPS)
- Certificate pinning for mobile apps
- Encrypted SQS messages

### Data Isolation

**Multi-Tenancy**:
- All database queries filtered by userId
- S3 bucket structure: /userId/documentId/filename
- Vector search scoped to user's documents only
- Cache entries tagged with userId

**SQL Injection Prevention**:
- Parameterized queries for all database operations
- ORM usage (SQLAlchemy) with automatic escaping
- Input validation and sanitization
- Prepared statements for pgvector queries

### Input Validation

**File Upload Validation**:
- File type whitelist: PDF, PNG, JPG, MP3, WAV, TXT, DOCX
- File size limits enforced (50MB free, 500MB premium)
- Virus scanning using ClamAV or AWS GuardDuty
- Content-Type verification (not just extension)

**Query Input Validation**:
- Maximum query length: 1000 characters
- XSS prevention: sanitize all user input
- SQL injection prevention: parameterized queries
- Command injection prevention: no shell execution

### API Security

**Rate Limiting**:
- Per-user limits: 100 requests/minute for queries, 10 uploads/hour
- IP-based limits: 1000 requests/minute per IP
- Exponential backoff for repeated failures
- 429 (Too Many Requests) response with Retry-After header

**CORS Configuration**:
- Whitelist allowed origins (app domain only)
- Credentials allowed for authenticated requests
- Preflight caching: 24 hours

**API Key Management**:
- API keys hashed before storage
- Key rotation every 90 days
- Revocation support
- Audit log for API key usage

### Secrets Management

**AWS Secrets Manager**:
- Database credentials rotated automatically
- LLM API keys stored securely
- Google OAuth client secrets encrypted
- Access controlled via IAM policies

**Environment Variables**:
- No secrets in code or version control
- Secrets injected at runtime
- Different secrets per environment (dev, staging, prod)

### Compliance and Privacy

**GDPR Compliance**:
- Right to access: users can export all their data
- Right to deletion: users can delete account and all data
- Data retention policy: deleted data purged after 30 days
- Privacy policy and terms of service

**Data Retention**:
- Active documents: retained indefinitely (or until user deletes)
- Deleted documents: soft delete with 30-day recovery period
- Study session logs: retained for 1 year
- Audit logs: retained for 7 years

**Audit Logging**:
- Log all authentication attempts
- Log all document uploads and deletions
- Log all API key usage
- Log all admin actions
- Logs stored in CloudWatch with 7-year retention

### Threat Mitigation

**DDoS Protection**:
- AWS Shield Standard (automatic)
- CloudFront for CDN and DDoS mitigation
- Rate limiting at API Gateway level
- Auto-scaling to handle traffic spikes

**Injection Attacks**:
- Parameterized queries prevent SQL injection
- Input sanitization prevents XSS
- No shell execution prevents command injection
- Content Security Policy (CSP) headers

**Data Leakage Prevention**:
- User ID filtering on all queries
- No cross-user data access
- Error messages don't expose sensitive info
- Logging excludes PII and sensitive data


## Dependencies

### Backend Dependencies

**Core Framework**:
- FastAPI 0.104+ (Python web framework)
- Uvicorn (ASGI server)
- Pydantic (data validation)

**Database**:
- psycopg2-binary (PostgreSQL driver)
- SQLAlchemy 2.0+ (ORM)
- pgvector (vector similarity extension)
- boto3 (AWS SDK for DynamoDB)
- redis-py (Redis client)

**AI/ML**:
- openai (OpenAI API client)
- langchain (RAG framework)
- sentence-transformers (embedding models)
- tiktoken (token counting)

**AWS Services**:
- boto3 (AWS SDK)
- AWS Textract (OCR)
- AWS Transcribe (speech-to-text)
- AWS S3 (object storage)
- AWS SQS (message queue)
- AWS Lambda (serverless compute)

**Authentication**:
- python-jose (JWT handling)
- passlib (password hashing)
- bcrypt (hashing algorithm)
- google-auth (Google OAuth)

**Utilities**:
- python-multipart (file upload handling)
- aiofiles (async file operations)
- httpx (async HTTP client)
- celery (task queue, alternative to Lambda)

### Frontend Dependencies

**Core Framework**:
- React 18+
- TypeScript 5+
- Vite (build tool)

**UI Components**:
- Material-UI or shadcn/ui (component library)
- react-dropzone (file upload)
- react-markdown (markdown rendering)
- recharts (data visualization)

**State Management**:
- React Query (server state)
- Zustand or Redux Toolkit (client state)

**Routing**:
- React Router 6+

**API Client**:
- axios or fetch API
- WebSocket client for real-time updates

**Authentication**:
- @react-oauth/google (Google OAuth)
- jwt-decode (JWT parsing)

### Infrastructure Dependencies

**Cloud Provider**: AWS (primary)

**Required AWS Services**:
- Aurora Postgres (with pgvector extension)
- DynamoDB
- ElastiCache for Redis
- S3
- SQS
- Lambda
- API Gateway
- CloudFront (CDN)
- Route 53 (DNS)
- CloudWatch (monitoring)
- Secrets Manager
- IAM (identity and access management)

**Optional Services**:
- AWS Textract (OCR)
- AWS Transcribe (speech-to-text)
- AWS Comprehend (NLP, optional)
- AWS GuardDuty (threat detection)

**Third-Party Services**:
- OpenAI API (embeddings and LLM)
- Cohere API (alternative embeddings)
- Anthropic Claude (alternative LLM)
- Google Drive API (integration)
- Stripe (payment processing)

**Development Tools**:
- Docker (containerization)
- Docker Compose (local development)
- LocalStack (AWS emulation)
- pytest (Python testing)
- Jest (JavaScript testing)
- GitHub Actions (CI/CD)

**Monitoring and Observability**:
- CloudWatch (AWS native)
- Prometheus (metrics)
- Grafana (dashboards)
- Sentry (error tracking)
- DataDog (optional, comprehensive monitoring)

### Version Requirements

**Python**: 3.11+
**Node.js**: 18+
**PostgreSQL**: 14+ (with pgvector extension)
**Redis**: 7+
**Docker**: 20+

### External API Quotas

**OpenAI API**:
- Embeddings: 3,000 requests/minute
- GPT-4: 10,000 requests/minute
- Rate limit handling: exponential backoff

**AWS Textract**:
- 15 transactions/second
- Async processing for large documents

**AWS Transcribe**:
- 100 concurrent jobs
- 4 hours max audio length

**Google Drive API**:
- 1,000 requests per 100 seconds per user
- 10,000 requests per 100 seconds per project
