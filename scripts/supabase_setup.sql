-- =============================================================================
-- Supabase Project Setup Script
-- Run this in the Supabase SQL Editor after creating your project.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Step 1: Enable the pgvector extension for vector similarity search.
-- This is required for storing and querying embedding vectors.
-- Supabase supports pgvector natively; just enable it here.
-- -----------------------------------------------------------------------------
CREATE EXTENSION IF NOT EXISTS vector;

-- -----------------------------------------------------------------------------
-- Step 2: Enable Row Level Security (RLS) on all user-data tables.
-- RLS ensures that database-level access control is enforced even if
-- application-level checks are bypassed.
-- -----------------------------------------------------------------------------
ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE study_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE flashcards ENABLE ROW LEVEL SECURITY;

-- -----------------------------------------------------------------------------
-- Step 3: (Optional) Verify extensions and RLS status.
-- Run these SELECT statements to confirm the setup is correct.
-- -----------------------------------------------------------------------------
-- SELECT * FROM pg_extension WHERE extname = 'vector';
-- SELECT tablename, rowsecurity FROM pg_tables
--   WHERE tablename IN ('documents', 'chunks', 'study_sessions', 'flashcards');
