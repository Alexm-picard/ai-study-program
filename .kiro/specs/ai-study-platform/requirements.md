# Requirements Document: AI Study Platform

## Introduction

The AI Study Platform transforms passive note-taking into active learning through evidence-based pedagogical techniques. The system ingests multimodal study materials (typed notes, handwritten notes, PDFs, lecture audio), processes them into a structured knowledge base using embeddings and vector search, and delivers personalized learning experiences through Socratic questioning, active recall, and spaced repetition. This requirements document captures all functional and non-functional requirements derived from the technical design, ensuring the system implements proven learning science principles that improve long-term retention and deep understanding.

## Glossary

- **System**: The AI Study Platform as a whole
- **Document_Upload_API**: Component handling multimodal document uploads and validation
- **Ingestion_Worker**: Lambda-based component processing documents through OCR, chunking, and embedding
- **RAG_Query_Engine**: Component executing retrieval-augmented generation with semantic caching
- **Spaced_Repetition_Scheduler**: Component managing flashcard review scheduling using SM-2 algorithm
- **Semantic_Cache_Manager**: Component reducing LLM costs through vector-based similarity matching
- **Google_Drive_Integration**: Component enabling document import from Google Drive
- **Vector_Database**: Aurora Postgres with pgvector for similarity search
- **Chunk**: Text segment with associated embedding vector
- **Embedding**: 1536-dimensional vector representation of text
- **Flashcard**: Study card with question, answer, and scheduling metadata
- **User**: Authenticated platform user with subscription tier
- **Document**: Uploaded study material (PDF, image, audio, or text)
- **Study_Session**: Period of active learning with queries and reviews
- **Tutoring_Mode**: Learning approach (Socratic, direct explanation, active recall, flashcard generation)
- **Subscription_Tier**: User access level (FREE, PREMIUM, ENTERPRISE)

## Requirements

### Requirement 1: Document Upload and Storage

**User Story:** As a student, I want to upload my study materials in various formats, so that I can build a comprehensive knowledge base for learning.

#### Acceptance Criteria

1. WHEN a user uploads a file, THE Document_Upload_API SHALL validate the file type against the whitelist (PDF, PNG, JPG, MP3, WAV, TXT, DOCX)
2. WHEN a user uploads a file, THE Document_Upload_API SHALL validate the file size is within the user's tier limit (50MB for FREE, 500MB for PREMIUM)
3. WHEN a file passes validation, THE Document_Upload_API SHALL store the file in S3 with URI format s3://bucket/userId/documentId/filename
4. WHEN a file is stored in S3, THE Document_Upload_API SHALL create a document record in the database with status PENDING
5. WHEN a document record is created, THE Document_Upload_API SHALL push a processing message to the SQS queue with a unique idempotency key
6. WHEN an upload is accepted, THE Document_Upload_API SHALL return a 202 response with documentId and estimated processing time
7. WHEN a file upload would exceed the user's storage quota, THE Document_Upload_API SHALL reject the upload with a 413 status code
8. WHEN a file is uploaded, THE Document_Upload_API SHALL increment the user's storageUsed by the file size
9. WHEN a user requests document status, THE Document_Upload_API SHALL return the current processing status (PENDING, PROCESSING, COMPLETED, FAILED)
10. WHEN a user requests their document list, THE Document_Upload_API SHALL return all documents belonging to that user with pagination support

### Requirement 2: Document Processing Pipeline

**User Story:** As a student, I want my uploaded documents to be automatically processed and made searchable, so that I can quickly find relevant information when studying.

#### Acceptance Criteria

1. WHEN the Ingestion_Worker receives a processing message, THE Ingestion_Worker SHALL check the processingId for idempotency
2. IF a processingId has already been processed, THEN THE Ingestion_Worker SHALL return success without reprocessing
3. WHEN processing begins, THE Ingestion_Worker SHALL update the document status to PROCESSING
4. WHEN a document is a PDF or image, THE Ingestion_Worker SHALL use AWS Textract to extract text via OCR
5. WHEN a document is an audio file, THE Ingestion_Worker SHALL use AWS Transcribe to convert speech to text
6. WHEN a document is plain text or DOCX, THE Ingestion_Worker SHALL extract text directly
7. IF text extraction returns empty content, THEN THE Ingestion_Worker SHALL update document status to FAILED with an error message
8. WHEN text is extracted, THE Ingestion_Worker SHALL chunk the text using the configured chunking strategy
9. WHEN text is chunked, THE Ingestion_Worker SHALL generate embeddings for each chunk in batches of up to 100
10. WHEN embeddings are generated, THE Ingestion_Worker SHALL store chunks with embeddings in the Vector_Database
11. WHEN all chunks are stored, THE Ingestion_Worker SHALL update the document status to COMPLETED
12. WHEN processing completes, THE Ingestion_Worker SHALL update the document metadata with totalChunks and processedAt timestamp
13. IF processing fails at any step, THEN THE Ingestion_Worker SHALL update document status to FAILED and store the error message
14. WHEN processing fails, THE Ingestion_Worker SHALL mark the processingId as failed in the idempotency store

### Requirement 3: Text Chunking

**User Story:** As a student, I want my documents to be intelligently divided into searchable segments, so that I can retrieve precise information relevant to my questions.

#### Acceptance Criteria

1. WHERE the chunking strategy is FIXED_SIZE, THE Ingestion_Worker SHALL create chunks of 500 tokens with 50 token overlap
2. WHERE the chunking strategy is SLIDING_WINDOW, THE Ingestion_Worker SHALL create chunks with 400 token windows and 200 token stride
3. WHERE the chunking strategy is SEMANTIC_PARAGRAPH, THE Ingestion_Worker SHALL split text by paragraph boundaries
4. WHEN creating chunks, THE Ingestion_Worker SHALL assign sequential chunkIndex values starting from 0
5. WHEN creating chunks, THE Ingestion_Worker SHALL store metadata including startPosition, endPosition, and pageNumber
6. WHEN chunking is complete, THE Ingestion_Worker SHALL ensure all chunks have non-empty content
7. WHEN chunking is complete, THE Ingestion_Worker SHALL ensure the total content coverage equals the original text

### Requirement 4: Embedding Generation

**User Story:** As a student, I want my study materials to be converted into semantic representations, so that the system can find conceptually related information even when exact keywords don't match.

#### Acceptance Criteria

1. WHEN generating embeddings, THE Ingestion_Worker SHALL process chunks in batches of up to 100
2. WHEN calling the embedding API, THE Ingestion_Worker SHALL use the OpenAI ada-002 model or equivalent
3. WHEN embeddings are generated, THE Ingestion_Worker SHALL ensure each embedding is a 1536-dimensional vector
4. WHEN embeddings are generated, THE Ingestion_Worker SHALL ensure each embedding vector is normalized with L2 norm approximately 1.0
5. WHEN embeddings are stored, THE Ingestion_Worker SHALL associate each embedding with its corresponding chunk content
6. IF the embedding API call fails, THEN THE Ingestion_Worker SHALL retry with exponential backoff up to 3 attempts
7. IF all embedding retries fail, THEN THE Ingestion_Worker SHALL mark the batch as failed for manual reprocessing

### Requirement 5: RAG Query Processing

**User Story:** As a student, I want to ask questions about my study materials and receive accurate answers based on my notes, so that I can clarify concepts and deepen my understanding.

#### Acceptance Criteria

1. WHEN a user submits a query, THE RAG_Query_Engine SHALL validate the query length is at most 1000 characters
2. WHEN a query is received, THE RAG_Query_Engine SHALL generate a query embedding using the same model as document embeddings
3. WHEN a query embedding is generated, THE RAG_Query_Engine SHALL check the Semantic_Cache_Manager for similar cached queries
4. IF a cached query has cosine similarity >= 0.95 with the current query, THEN THE RAG_Query_Engine SHALL return the cached response
5. IF no cache hit occurs, THEN THE RAG_Query_Engine SHALL execute vector similarity search on the Vector_Database
6. WHEN executing vector search, THE RAG_Query_Engine SHALL filter results to only include chunks belonging to the requesting user
7. WHEN executing vector search, THE RAG_Query_Engine SHALL retrieve the top 10 chunks with similarity >= 0.7
8. IF no chunks meet the similarity threshold, THEN THE RAG_Query_Engine SHALL return a response indicating insufficient information with confidence 0.0
9. WHEN relevant chunks are found, THE RAG_Query_Engine SHALL rerank them using a cross-encoder and select the top 5
10. WHEN constructing the prompt, THE RAG_Query_Engine SHALL include the selected chunks as context
11. WHEN constructing the prompt, THE RAG_Query_Engine SHALL format the prompt according to the specified tutoring mode
12. WHEN calling the LLM, THE RAG_Query_Engine SHALL set temperature to 0.7 and maximum tokens to 500
13. WHEN the LLM response is received, THE RAG_Query_Engine SHALL extract follow-up questions from the response
14. WHEN the LLM response is received, THE RAG_Query_Engine SHALL generate flashcards from the question and answer
15. WHEN a response is generated, THE RAG_Query_Engine SHALL cache it with the query embedding and TTL of 3600 seconds
16. WHEN a response is returned, THE RAG_Query_Engine SHALL include source chunk references and confidence score

### Requirement 6: Semantic Caching

**User Story:** As a student, I want the system to respond quickly to similar questions I've asked before, so that I can get immediate answers without waiting for AI processing.

#### Acceptance Criteria

1. WHEN checking the cache, THE Semantic_Cache_Manager SHALL compute cosine similarity between the query embedding and all cached query embeddings for the user
2. WHEN a cached query has similarity >= 0.95, THE Semantic_Cache_Manager SHALL return the cached response as a cache hit
3. WHEN no cached query has similarity >= 0.95, THE Semantic_Cache_Manager SHALL return a cache miss
4. WHEN storing a cache entry, THE Semantic_Cache_Manager SHALL store the query embedding, response, userId, and timestamp
5. WHEN storing a cache entry, THE Semantic_Cache_Manager SHALL set a TTL of 3600 seconds (1 hour)
6. WHEN a cache hit occurs, THE Semantic_Cache_Manager SHALL increment the hit counter for that cache entry
7. WHEN a user uploads a new document, THE Semantic_Cache_Manager SHALL invalidate all cache entries for that user
8. WHILE the cache is full, THE Semantic_Cache_Manager SHALL evict entries using the LRU (Least Recently Used) policy

### Requirement 7: Tutoring Modes

**User Story:** As a student, I want to choose different learning approaches based on my needs, so that I can learn in the way that works best for me.

#### Acceptance Criteria

1. WHERE the tutoring mode is SOCRATIC_QUESTIONING, THE RAG_Query_Engine SHALL respond with 2-3 guiding questions instead of direct answers
2. WHERE the tutoring mode is DIRECT_EXPLANATION, THE RAG_Query_Engine SHALL provide clear explanations with source citations
3. WHERE the tutoring mode is ACTIVE_RECALL, THE RAG_Query_Engine SHALL ask the user to retrieve information from memory before providing hints
4. WHERE the tutoring mode is FLASHCARD_GENERATION, THE RAG_Query_Engine SHALL generate 3-5 flashcards covering key concepts from the context
5. WHEN constructing prompts, THE RAG_Query_Engine SHALL include system instructions appropriate to the selected tutoring mode

### Requirement 8: Spaced Repetition Scheduling

**User Story:** As a student, I want to review flashcards at optimal intervals based on my performance, so that I can maximize long-term retention with minimal study time.

#### Acceptance Criteria

1. WHEN a user requests due flashcards, THE Spaced_Repetition_Scheduler SHALL query DynamoDB for cards where nextReviewTime <= current time
2. WHEN querying due cards, THE Spaced_Repetition_Scheduler SHALL filter results to only include cards belonging to the requesting user
3. WHEN a user submits a flashcard review, THE Spaced_Repetition_Scheduler SHALL validate the quality rating is between 0 and 5 inclusive
4. WHEN calculating the next interval, THE Spaced_Repetition_Scheduler SHALL update the easiness factor using the SM-2 formula
5. WHEN updating the easiness factor, THE Spaced_Repetition_Scheduler SHALL ensure it never falls below 1.3
6. WHEN the quality rating is less than 3, THE Spaced_Repetition_Scheduler SHALL reset the interval to 1 day and repetitions to 0
7. WHEN the quality rating is 3 or higher and repetitions is 0, THE Spaced_Repetition_Scheduler SHALL set the interval to 1 day
8. WHEN the quality rating is 3 or higher and repetitions is 1, THE Spaced_Repetition_Scheduler SHALL set the interval to 6 days
9. WHEN the quality rating is 3 or higher and repetitions is 2 or more, THE Spaced_Repetition_Scheduler SHALL calculate the interval as round(previous_interval * easiness_factor)
10. WHEN the response time exceeds 30 seconds, THE Spaced_Repetition_Scheduler SHALL reduce the calculated interval by 10%
11. WHEN the interval is calculated, THE Spaced_Repetition_Scheduler SHALL ensure it is at least 1 day
12. WHEN a review is submitted, THE Spaced_Repetition_Scheduler SHALL update the card's nextReviewTime to current time plus the calculated interval
13. WHEN a review is submitted, THE Spaced_Repetition_Scheduler SHALL increment the card's repetitions count if quality >= 3
14. WHEN a review is submitted, THE Spaced_Repetition_Scheduler SHALL record the review in the study session history

### Requirement 9: Flashcard Creation

**User Story:** As a student, I want the system to automatically generate flashcards from my study sessions, so that I can build a review deck without manual effort.

#### Acceptance Criteria

1. WHEN the RAG_Query_Engine generates a response, THE RAG_Query_Engine SHALL extract potential flashcard content from the question and answer
2. WHEN creating a flashcard, THE Spaced_Repetition_Scheduler SHALL store the question, answer, sourceChunkId, and userId
3. WHEN creating a flashcard, THE Spaced_Repetition_Scheduler SHALL initialize easinessFactor to 2.5
4. WHEN creating a flashcard, THE Spaced_Repetition_Scheduler SHALL initialize interval to 1 day
5. WHEN creating a flashcard, THE Spaced_Repetition_Scheduler SHALL initialize repetitions to 0
6. WHEN creating a flashcard, THE Spaced_Repetition_Scheduler SHALL set nextReviewTime to current time plus 1 day
7. WHEN a user is offered generated flashcards, THE System SHALL allow the user to accept or reject each flashcard before adding to their deck

### Requirement 10: Google Drive Integration

**User Story:** As a student, I want to import my study materials directly from Google Drive, so that I can easily add documents I already have stored in the cloud.

#### Acceptance Criteria

1. WHEN a user initiates Google Drive connection, THE Google_Drive_Integration SHALL generate an OAuth 2.0 authorization URL
2. WHEN a user completes OAuth authorization, THE Google_Drive_Integration SHALL exchange the authorization code for access and refresh tokens
3. WHEN tokens are received, THE Google_Drive_Integration SHALL store them encrypted in the database
4. WHEN a user requests their Drive files, THE Google_Drive_Integration SHALL list files using the stored access token
5. IF the access token is expired, THEN THE Google_Drive_Integration SHALL refresh it using the refresh token
6. WHEN a user selects a file to import, THE Google_Drive_Integration SHALL download the file from Google Drive
7. WHEN a file is downloaded, THE Google_Drive_Integration SHALL route it to the Document_Upload_API for processing
8. WHEN importing a file, THE Google_Drive_Integration SHALL enforce the user's storage quota
9. WHERE continuous sync is enabled, THE Google_Drive_Integration SHALL use webhook notifications to detect file changes
10. IF the Google Drive API returns an error, THEN THE Google_Drive_Integration SHALL return an actionable error message to the user

### Requirement 11: User Authentication and Authorization

**User Story:** As a student, I want to securely access my study materials and ensure no one else can see my private notes, so that my learning data remains confidential.

#### Acceptance Criteria

1. WHEN a user registers, THE System SHALL hash the password using bcrypt with at least 12 rounds
2. WHEN a user logs in, THE System SHALL validate credentials and issue a JWT access token with 1 hour expiration
3. WHEN a user logs in, THE System SHALL issue a refresh token with 30 day expiration
4. WHEN an access token expires, THE System SHALL allow the user to obtain a new access token using the refresh token
5. WHEN a user makes an API request, THE System SHALL validate the JWT access token
6. WHEN accessing documents or chunks, THE System SHALL filter all queries by the authenticated user's userId
7. WHEN accessing flashcards, THE System SHALL ensure the flashcard belongs to the authenticated user
8. WHERE a user has the PREMIUM subscription tier, THE System SHALL allow API key authentication for programmatic access
9. WHEN a user exceeds 100 requests per minute, THE System SHALL return a 429 status code with Retry-After header
10. WHERE multi-factor authentication is enabled, THE System SHALL require a second factor after password validation

### Requirement 12: Data Isolation and Security

**User Story:** As a student, I want my study materials to be completely private and isolated from other users, so that I can trust the platform with sensitive academic information.

#### Acceptance Criteria

1. WHEN executing vector search, THE Vector_Database SHALL filter all results to only include chunks where userId matches the requesting user
2. WHEN storing chunks, THE System SHALL associate each chunk with the userId of the document owner
3. WHEN caching responses, THE Semantic_Cache_Manager SHALL tag each cache entry with the userId
4. WHEN retrieving cached responses, THE Semantic_Cache_Manager SHALL only return cache entries matching the requesting user's userId
5. WHEN storing files in S3, THE System SHALL use the path structure /userId/documentId/filename
6. WHEN querying documents, THE Document_Upload_API SHALL filter results by the authenticated user's userId
7. WHEN a user deletes their account, THE System SHALL delete all documents, chunks, flashcards, and cache entries belonging to that user
8. WHEN storing data in the database, THE System SHALL use parameterized queries to prevent SQL injection
9. WHEN accepting user input, THE System SHALL sanitize input to prevent XSS attacks
10. WHEN communicating with external services, THE System SHALL use TLS 1.3 encryption

### Requirement 13: Storage Quota Management

**User Story:** As a student, I want to understand my storage usage and limits, so that I can manage my documents effectively within my subscription tier.

#### Acceptance Criteria

1. WHERE a user has FREE subscription tier, THE System SHALL set storageLimit to 100 MB
2. WHERE a user has PREMIUM subscription tier, THE System SHALL set storageLimit to 10 GB
3. WHERE a user has ENTERPRISE subscription tier, THE System SHALL set storageLimit to unlimited (represented as a very large number)
4. WHEN a user uploads a document, THE System SHALL verify that storageUsed + file size <= storageLimit
5. IF an upload would exceed the storage limit, THEN THE System SHALL reject the upload with a 413 status code and descriptive error message
6. WHEN a document upload is accepted, THE System SHALL increment the user's storageUsed by the file size
7. WHEN a user deletes a document, THE System SHALL decrement the user's storageUsed by the file size
8. WHEN a user requests their storage usage, THE System SHALL return storageUsed, storageLimit, and a breakdown by document
9. THE System SHALL ensure storageUsed is never negative
10. THE System SHALL ensure storageUsed never exceeds storageLimit

### Requirement 14: File Type Validation

**User Story:** As a student, I want the system to accept common study material formats, so that I can upload my notes regardless of how I created them.

#### Acceptance Criteria

1. WHEN a user uploads a file, THE Document_Upload_API SHALL validate the file extension against the whitelist (pdf, png, jpg, jpeg, mp3, wav, txt, docx)
2. WHEN a user uploads a file, THE Document_Upload_API SHALL validate the Content-Type header matches the file extension
3. IF a file type is not in the whitelist, THEN THE Document_Upload_API SHALL reject the upload with a 400 status code
4. WHEN a file passes type validation, THE Document_Upload_API SHALL scan the file for viruses using ClamAV or AWS GuardDuty
5. IF a virus is detected, THEN THE Document_Upload_API SHALL reject the upload and log the security event

### Requirement 15: Error Handling and Recovery

**User Story:** As a student, I want the system to handle errors gracefully and provide clear feedback, so that I understand what went wrong and how to fix it.

#### Acceptance Criteria

1. IF document processing fails due to OCR/transcription errors, THEN THE System SHALL update document status to FAILED with a descriptive error message
2. IF document processing fails, THEN THE System SHALL allow the user to retry processing up to 3 times
3. IF the embedding API times out, THEN THE Ingestion_Worker SHALL retry with exponential backoff up to 3 attempts
4. IF all embedding retries fail, THEN THE Ingestion_Worker SHALL mark the batch as failed and alert monitoring
5. IF the Vector_Database connection fails, THEN THE System SHALL return a 503 status code and implement circuit breaker pattern
6. IF a cache entry is corrupted, THEN THE Semantic_Cache_Manager SHALL delete the corrupted entry and treat it as a cache miss
7. IF the Google Drive API returns an error, THEN THE Google_Drive_Integration SHALL provide an actionable error message to the user
8. IF a Lambda worker crashes during processing, THEN THE System SHALL allow the processing lock to expire after 10 minutes for retry
9. WHEN an error occurs, THE System SHALL log the error with context for debugging
10. WHEN a critical error occurs, THE System SHALL alert the on-call engineer if the outage exceeds 5 minutes

### Requirement 16: Performance and Latency

**User Story:** As a student, I want the system to respond quickly to my queries, so that I can maintain focus and flow during study sessions.

#### Acceptance Criteria

1. WHEN a document upload is accepted, THE Document_Upload_API SHALL respond within 500 milliseconds
2. WHEN a RAG query results in a cache hit, THE RAG_Query_Engine SHALL respond within 2 seconds
3. WHEN a RAG query results in a cache miss, THE RAG_Query_Engine SHALL respond within 5 seconds
4. WHEN executing vector search, THE Vector_Database SHALL return top-10 results within 500 milliseconds
5. WHEN a user requests due flashcards, THE Spaced_Repetition_Scheduler SHALL respond within 200 milliseconds
6. WHEN a user submits a flashcard review, THE Spaced_Repetition_Scheduler SHALL respond within 100 milliseconds
7. WHEN processing a document, THE Ingestion_Worker SHALL complete processing within 30-120 seconds depending on file size
8. THE System SHALL support 1,000 concurrent RAG queries per second at peak load
9. THE System SHALL support 5,000 flashcard reviews per second at peak load
10. THE System SHALL support 100 concurrent Lambda workers for document processing

### Requirement 17: Caching and Cost Optimization

**User Story:** As a platform operator, I want to minimize LLM API costs through intelligent caching, so that the service remains economically sustainable.

#### Acceptance Criteria

1. WHEN a RAG query is processed, THE Semantic_Cache_Manager SHALL check for cached responses before calling the LLM
2. THE Semantic_Cache_Manager SHALL achieve at least 40% cache hit rate across all queries
3. WHEN caching a response, THE Semantic_Cache_Manager SHALL set a TTL of 3600 seconds
4. WHEN the cache is full, THE Semantic_Cache_Manager SHALL evict entries using the LRU policy
5. WHEN generating embeddings, THE Ingestion_Worker SHALL batch up to 100 chunks per API call to reduce costs
6. WHEN calling the LLM, THE RAG_Query_Engine SHALL enforce a maximum token limit of 500 to control costs
7. THE System SHALL track and report cost savings from semantic caching
8. THE System SHALL track and report embedding generation costs per document
9. THE System SHALL track and report LLM inference costs per query
10. WHEN storing documents in S3, THE System SHALL use Intelligent-Tiering for automatic cost optimization

### Requirement 18: Monitoring and Observability

**User Story:** As a platform operator, I want comprehensive monitoring and alerting, so that I can maintain system reliability and quickly respond to issues.

#### Acceptance Criteria

1. THE System SHALL record P50, P95, and P99 latency metrics for all API endpoints
2. THE System SHALL record cache hit rate for the Semantic_Cache_Manager
3. THE System SHALL record document processing success rate
4. THE System SHALL record vector search recall@10 metric
5. THE System SHALL record flashcard retention rate after 30 days
6. WHEN API latency P95 exceeds 5 seconds, THE System SHALL trigger an alert
7. WHEN error rate exceeds 1%, THE System SHALL trigger an alert
8. WHEN cache hit rate falls below 30%, THE System SHALL trigger an alert
9. WHEN database connection pool utilization exceeds 80%, THE System SHALL trigger an alert
10. WHEN Lambda concurrent executions exceed 80, THE System SHALL trigger an alert
11. THE System SHALL log all authentication attempts with timestamps and IP addresses
12. THE System SHALL log all document uploads and deletions for audit purposes
13. THE System SHALL log all API key usage for security auditing

### Requirement 19: Data Encryption

**User Story:** As a student, I want my study materials to be encrypted both in storage and during transmission, so that my academic data remains secure.

#### Acceptance Criteria

1. WHEN storing files in S3, THE System SHALL enable server-side encryption (SSE-S3)
2. WHEN storing data in Aurora Postgres, THE System SHALL enable encryption at rest using AWS KMS
3. WHEN storing data in DynamoDB, THE System SHALL enable encryption at rest
4. WHEN storing data in Redis, THE System SHALL enable encryption at rest if supported by the provider
5. WHEN communicating via API, THE System SHALL use TLS 1.3 encryption
6. WHEN sending messages to SQS, THE System SHALL encrypt message content
7. THE System SHALL enforce HTTPS for all API communications and redirect HTTP requests to HTTPS
8. WHEN storing OAuth tokens, THE System SHALL encrypt them before storage
9. WHEN storing API keys, THE System SHALL hash them using a secure hashing algorithm
10. WHEN storing database credentials, THE System SHALL use AWS Secrets Manager with automatic rotation

### Requirement 20: Compliance and Data Retention

**User Story:** As a student, I want control over my data including the ability to export and delete it, so that I can exercise my privacy rights.

#### Acceptance Criteria

1. WHEN a user requests data export, THE System SHALL provide all documents, chunks, flashcards, and study session data in a machine-readable format
2. WHEN a user deletes their account, THE System SHALL soft-delete all user data with a 30-day recovery period
3. WHEN the recovery period expires, THE System SHALL permanently delete all user data
4. THE System SHALL retain active documents indefinitely until the user deletes them
5. THE System SHALL retain study session logs for 1 year
6. THE System SHALL retain audit logs for 7 years
7. WHEN a user deletes a document, THE System SHALL soft-delete it with a 30-day recovery period
8. WHEN a user requests document recovery within 30 days, THE System SHALL restore the document and its chunks
9. THE System SHALL provide a privacy policy and terms of service accessible to all users
10. THE System SHALL comply with GDPR requirements for data access, deletion, and portability
