-- =============================================================================
-- Supabase Row Level Security (RLS) Policies
-- Run this in the Supabase SQL Editor AFTER running supabase_setup.sql and
-- after Alembic has applied all migrations (so the tables exist).
--
-- Auth strategy: Clerk (not Supabase Auth)
-- ─────────────────────────────────────────
-- Clerk issues JWTs whose `sub` claim contains the Clerk user ID.
-- We forward that JWT to Supabase by setting the Authorization header on every
-- request.  Supabase exposes the raw JWT payload via auth.jwt().
--
-- The helper function `clerk_user_id()` extracts the `sub` claim so that
-- policies stay readable.  The `user_id` column in every table stores the
-- Clerk user ID as a TEXT / VARCHAR value.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Helper: extract the Clerk user ID from the current JWT's `sub` claim.
-- This is used in every RLS policy below.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION clerk_user_id()
RETURNS TEXT
LANGUAGE sql
STABLE
AS $$
  -- auth.jwt() returns the decoded JWT payload as JSONB.
  -- The `sub` claim is the Clerk user ID (e.g. "user_2abc...").
  SELECT auth.jwt() ->> 'sub';
$$;

-- =============================================================================
-- Table: documents
-- =============================================================================

-- SELECT: users can only read their own documents
CREATE POLICY "documents_select_own"
  ON documents
  FOR SELECT
  USING (user_id::TEXT = clerk_user_id());

-- INSERT: users can only insert rows for themselves
CREATE POLICY "documents_insert_own"
  ON documents
  FOR INSERT
  WITH CHECK (user_id::TEXT = clerk_user_id());

-- UPDATE: users can only update their own documents
CREATE POLICY "documents_update_own"
  ON documents
  FOR UPDATE
  USING (user_id::TEXT = clerk_user_id())
  WITH CHECK (user_id::TEXT = clerk_user_id());

-- DELETE: users can only delete their own documents
CREATE POLICY "documents_delete_own"
  ON documents
  FOR DELETE
  USING (user_id::TEXT = clerk_user_id());

-- =============================================================================
-- Table: chunks
-- =============================================================================

CREATE POLICY "chunks_select_own"
  ON chunks
  FOR SELECT
  USING (user_id::TEXT = clerk_user_id());

CREATE POLICY "chunks_insert_own"
  ON chunks
  FOR INSERT
  WITH CHECK (user_id::TEXT = clerk_user_id());

CREATE POLICY "chunks_update_own"
  ON chunks
  FOR UPDATE
  USING (user_id::TEXT = clerk_user_id())
  WITH CHECK (user_id::TEXT = clerk_user_id());

CREATE POLICY "chunks_delete_own"
  ON chunks
  FOR DELETE
  USING (user_id::TEXT = clerk_user_id());

-- =============================================================================
-- Table: study_sessions
-- =============================================================================

CREATE POLICY "study_sessions_select_own"
  ON study_sessions
  FOR SELECT
  USING (user_id::TEXT = clerk_user_id());

CREATE POLICY "study_sessions_insert_own"
  ON study_sessions
  FOR INSERT
  WITH CHECK (user_id::TEXT = clerk_user_id());

CREATE POLICY "study_sessions_update_own"
  ON study_sessions
  FOR UPDATE
  USING (user_id::TEXT = clerk_user_id())
  WITH CHECK (user_id::TEXT = clerk_user_id());

CREATE POLICY "study_sessions_delete_own"
  ON study_sessions
  FOR DELETE
  USING (user_id::TEXT = clerk_user_id());

-- =============================================================================
-- Table: flashcards
-- =============================================================================

CREATE POLICY "flashcards_select_own"
  ON flashcards
  FOR SELECT
  USING (user_id::TEXT = clerk_user_id());

CREATE POLICY "flashcards_insert_own"
  ON flashcards
  FOR INSERT
  WITH CHECK (user_id::TEXT = clerk_user_id());

CREATE POLICY "flashcards_update_own"
  ON flashcards
  FOR UPDATE
  USING (user_id::TEXT = clerk_user_id())
  WITH CHECK (user_id::TEXT = clerk_user_id());

CREATE POLICY "flashcards_delete_own"
  ON flashcards
  FOR DELETE
  USING (user_id::TEXT = clerk_user_id());

-- =============================================================================
-- Service-role bypass note
-- =============================================================================
-- The Supabase service-role key bypasses RLS entirely.  Use it only in
-- trusted server-side contexts (e.g. Alembic migrations, admin scripts).
-- Never expose the service-role key to the frontend or untrusted clients.
-- =============================================================================
