-- Top-5 EXPLAIN ANALYZE captures.
--
-- Run on a freshly-migrated DB with realistic data volume. The query
-- shapes mirror the SQL emitted by the application — keep these in
-- sync when refactoring.
--
-- Output goes to docs/performance/<date>-capture.txt for diffing.

\timing on
\set ON_ERROR_STOP on

-- ──────────────────────────────────────────────────────────────────
-- 1. GET /documents — keyset pagination
--    Source: api/documents/crud.py list_documents
-- ──────────────────────────────────────────────────────────────────
\echo
\echo === documents-list (keyset) ===
EXPLAIN (ANALYZE, BUFFERS, VERBOSE)
SELECT *
FROM documents
WHERE user_id = '00000000-0000-0000-0000-000000000001'
  AND deleted_at IS NULL
  AND (created_at, document_id) <
      ('2026-04-24 00:00:00+00', '00000000-0000-0000-0000-000000000099')
ORDER BY created_at DESC, document_id DESC
LIMIT 21;

-- ──────────────────────────────────────────────────────────────────
-- 2. RAG vector retrieval — chunks ORDER BY embedding <=> q LIMIT 20
--    Source: services/vector_search.py vector_search_multi
--    HNSW index: chunks_embedding_idx (m=16, ef_construction=64)
-- ──────────────────────────────────────────────────────────────────
\echo
\echo === vector-search (HNSW) ===
EXPLAIN (ANALYZE, BUFFERS, VERBOSE)
SELECT chunk_id, document_id, content, chunk_index,
       1 - (embedding <=> ('[' || repeat('0.01,', 1023) || '0.01]')::vector) AS similarity
FROM chunks
WHERE user_id = '00000000-0000-0000-0000-000000000001'
ORDER BY embedding <=> ('[' || repeat('0.01,', 1023) || '0.01]')::vector
LIMIT 20;

-- ──────────────────────────────────────────────────────────────────
-- 3. GET /study/flashcards/due
--    Source: services/flashcard_service.py get_due_cards
--    Index: idx_flashcards_user_next_review (user_id, next_review_time)
-- ──────────────────────────────────────────────────────────────────
\echo
\echo === due-flashcards ===
EXPLAIN (ANALYZE, BUFFERS, VERBOSE)
SELECT *
FROM flashcards
WHERE user_id = '00000000-0000-0000-0000-000000000001'
  AND next_review_time <= now()
ORDER BY next_review_time ASC
LIMIT 100;

-- ──────────────────────────────────────────────────────────────────
-- 4. GET /study/chat/sessions — N+1 fix via LEFT JOIN COUNT
--    Source: api/study/chat.py list_chat_sessions
-- ──────────────────────────────────────────────────────────────────
\echo
\echo === chat-sessions-list ===
EXPLAIN (ANALYZE, BUFFERS, VERBOSE)
SELECT s.session_id, s.title, s.tutoring_mode, s.document_id,
       s.created_at, s.last_message_at,
       COALESCE(mc.message_count, 0) AS message_count
FROM chat_sessions s
LEFT JOIN (
    SELECT session_id, count(*) AS message_count
    FROM chat_messages
    GROUP BY session_id
) mc ON mc.session_id = s.session_id
WHERE s.user_id = '00000000-0000-0000-0000-000000000001'
ORDER BY s.last_message_at DESC NULLS LAST, s.created_at DESC
LIMIT 200;

-- ──────────────────────────────────────────────────────────────────
-- 5. compute_flashcard_aggregates — SQL push-down for analytics
--    Source: api/study/_analytics_helpers.py
-- ──────────────────────────────────────────────────────────────────
\echo
\echo === analytics-aggregates ===
EXPLAIN (ANALYZE, BUFFERS, VERBOSE)
SELECT
    count(*) AS total_cards,
    avg(easiness_factor) AS avg_ef,
    sum(CASE WHEN easiness_factor >= 2.5 THEN 1 ELSE 0 END) AS easy,
    sum(CASE WHEN easiness_factor >= 1.5 AND easiness_factor < 2.5 THEN 1 ELSE 0 END) AS medium,
    sum(CASE WHEN easiness_factor < 1.5 THEN 1 ELSE 0 END) AS hard,
    sum(CASE WHEN next_review_time <= now() THEN 1 ELSE 0 END) AS due_today
FROM flashcards
WHERE user_id = '00000000-0000-0000-0000-000000000001';

\echo
\echo === capture complete ===
