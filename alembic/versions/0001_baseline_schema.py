"""Baseline schema — squashes all 26 prior migrations into a single root migration.

This migration creates the complete StudyForesight schema from scratch.
On a fresh database it runs in full.  On an existing database that already has
all prior migrations applied, run scripts/squash_migrations.py first to
replace the old alembic_version entries with this revision.

Revision ID: 0001_baseline
Revises:     None  (root migration)
Create Date: 2026-04-16
"""

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# ---------------------------------------------------------------------------
# Revision identifiers
# ---------------------------------------------------------------------------
revision: str = "0001_baseline"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# ---------------------------------------------------------------------------
# Upgrade — create the full schema in dependency order
# ---------------------------------------------------------------------------


def upgrade() -> None:
    # ------------------------------------------------------------------
    # Extensions
    # ------------------------------------------------------------------
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    # ------------------------------------------------------------------
    # users
    # ------------------------------------------------------------------
    op.create_table(
        "users",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            nullable=False,
        ),
        sa.Column("clerk_user_id", sa.String(255), nullable=True, unique=True),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        # VARCHAR-backed enum — easier to add values than a PG ENUM type
        sa.Column("subscription_tier", sa.String(20), nullable=False, server_default="FREE"),
        sa.Column("storage_used", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("storage_limit", sa.Integer(), nullable=False, server_default="104857600"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("permanent_delete_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_users_clerk_user_id", "users", ["clerk_user_id"], unique=True)
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_deleted_at", "users", ["deleted_at"])

    # ------------------------------------------------------------------
    # documents
    # ------------------------------------------------------------------
    op.create_table(
        "documents",
        sa.Column(
            "document_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.user_id"),
            nullable=False,
        ),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("file_type", sa.String(20), nullable=False),
        # Renamed from s3_uri in the baseline (storage_uri is the canonical name going forward)
        sa.Column("storage_uri", sa.String(512), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column(
            "processing_status",
            sa.String(20),
            nullable=False,
            server_default="PENDING",
        ),
        sa.Column(
            "chunking_strategy",
            sa.String(30),
            nullable=False,
            server_default="FIXED_SIZE",
        ),
        sa.Column("total_chunks", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("permanent_delete_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("file_hash", sa.String(64), nullable=True),
        sa.Column("drive_file_id", sa.String(256), nullable=True),
        sa.Column(
            "preview_status",
            sa.String(20),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("preview_type", sa.String(20), nullable=True),
        sa.Column("preview_data", postgresql.JSONB(), nullable=True),
    )
    op.create_index("ix_documents_user_id", "documents", ["user_id"])
    op.create_index("ix_documents_processing_status", "documents", ["processing_status"])
    op.create_index("ix_documents_deleted_at", "documents", ["deleted_at"])
    op.create_index("ix_documents_file_hash", "documents", ["file_hash"])
    op.create_index("ix_documents_drive_file_id", "documents", ["drive_file_id"])
    # Composite index: user dashboard listing (filter by user + deleted_at, sort by created_at)
    op.create_index(
        "ix_documents_user_id_deleted_at_created_at",
        "documents",
        ["user_id", "deleted_at", sa.text("created_at DESC")],
    )

    # ------------------------------------------------------------------
    # chunks  (embedding column added via raw SQL — pgvector DDL)
    # ------------------------------------------------------------------
    op.create_table(
        "chunks",
        sa.Column(
            "chunk_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            nullable=False,
        ),
        sa.Column(
            "document_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("documents.document_id"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.user_id"),
            nullable=False,
        ),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("chunk_metadata", sa.JSON(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
    )
    # Add pgvector column outside of create_table — Alembic doesn't natively handle the type
    op.execute("ALTER TABLE chunks ADD COLUMN embedding vector(1024)")

    op.create_index("ix_chunks_document_id", "chunks", ["document_id"])
    op.create_index("ix_chunks_user_id", "chunks", ["user_id"])
    # Composite: ordered chunk retrieval within a document
    op.create_index(
        "ix_chunks_document_id_chunk_index",
        "chunks",
        ["document_id", "chunk_index"],
    )
    # HNSW index for cosine-similarity ANN search on embeddings
    op.execute(
        """
        CREATE INDEX chunks_embedding_hnsw_idx
        ON chunks
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64)
        """
    )

    # ------------------------------------------------------------------
    # flashcards
    # ------------------------------------------------------------------
    op.create_table(
        "flashcards",
        sa.Column(
            "card_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("source_chunk_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("easiness_factor", sa.Float(), nullable=False, server_default="2.5"),
        sa.Column("interval", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("repetitions", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_review_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column("last_reviewed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_flashcards_user_id", "flashcards", ["user_id"])
    # Composite: due-card queries filter by user_id then sort by next_review_time
    op.create_index(
        "ix_flashcards_user_id_next_review_time",
        "flashcards",
        ["user_id", "next_review_time"],
    )
    # Functional index for case-insensitive deduplication
    op.execute(
        "CREATE INDEX ix_flashcards_user_id_question_lower "
        "ON flashcards (user_id, lower(question))"
    )

    # ------------------------------------------------------------------
    # study_sessions
    # ------------------------------------------------------------------
    op.create_table(
        "study_sessions",
        sa.Column(
            "session_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.user_id"),
            nullable=False,
        ),
        sa.Column(
            "start_time",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column("end_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("questions_asked", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("flashcards_reviewed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("average_confidence", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column(
            "topics_discussed",
            postgresql.ARRAY(sa.String()),
            nullable=True,
        ),
    )
    op.create_index("ix_study_sessions_user_id", "study_sessions", ["user_id"])

    # ------------------------------------------------------------------
    # chat_sessions
    # ------------------------------------------------------------------
    op.create_table(
        "chat_sessions",
        sa.Column(
            "session_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.user_id"),
            nullable=False,
        ),
        sa.Column("title", sa.String(255), nullable=False, server_default="New Chat"),
        sa.Column(
            "tutoring_mode",
            sa.String(50),
            nullable=False,
            server_default="direct_explanation",
        ),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_chat_sessions_user_id", "chat_sessions", ["user_id"])

    # ------------------------------------------------------------------
    # chat_messages
    # ------------------------------------------------------------------
    op.create_table(
        "chat_messages",
        sa.Column(
            "message_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            nullable=False,
        ),
        sa.Column(
            "session_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("chat_sessions.session_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("source_chunks", postgresql.JSONB(), nullable=True),
        sa.Column("generated_flashcards", postgresql.JSONB(), nullable=True),
        sa.Column("follow_up_questions", postgresql.JSONB(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
    )
    op.create_index("ix_chat_messages_session_id", "chat_messages", ["session_id"])

    # ------------------------------------------------------------------
    # oauth_tokens
    # ------------------------------------------------------------------
    op.create_table(
        "oauth_tokens",
        sa.Column(
            "token_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.user_id"),
            nullable=False,
        ),
        sa.Column("provider", sa.String(50), nullable=False),
        sa.Column("encrypted_access_token", sa.LargeBinary(), nullable=False),
        sa.Column("encrypted_refresh_token", sa.LargeBinary(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
    )
    op.create_index("ix_oauth_tokens_user_id", "oauth_tokens", ["user_id"])

    # ------------------------------------------------------------------
    # user_preferences
    # ------------------------------------------------------------------
    op.create_table(
        "user_preferences",
        sa.Column(
            "pref_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("daily_flashcards_goal", sa.Integer(), nullable=False, server_default="20"),
        sa.Column("daily_study_minutes_goal", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("daily_documents_goal", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("notifications_enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
    )
    op.create_index("ix_user_preferences_user_id", "user_preferences", ["user_id"], unique=True)

    # ------------------------------------------------------------------
    # api_usage
    # ------------------------------------------------------------------
    op.create_table(
        "api_usage",
        sa.Column(
            "usage_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.user_id"),
            nullable=False,
        ),
        sa.Column("request_id", sa.String(64), nullable=False, unique=True),
        sa.Column("endpoint", sa.String(255), nullable=False),
        sa.Column("api_provider", sa.String(50), nullable=False),
        sa.Column("api_operation", sa.String(100), nullable=False),
        sa.Column("model_used", sa.String(100), nullable=True),
        sa.Column("prompt_tokens", sa.Integer(), nullable=True),
        sa.Column("completion_tokens", sa.Integer(), nullable=True),
        sa.Column("total_tokens", sa.Integer(), nullable=True),
        sa.Column("estimated_cost_usd", sa.Numeric(10, 6), nullable=False),
        sa.Column("actual_cost_usd", sa.Numeric(10, 6), nullable=True),
        sa.Column("request_metadata", postgresql.JSONB(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column("response_time_ms", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="success"),
        sa.Column("error_message", sa.Text(), nullable=True),
    )
    op.create_index("ix_api_usage_user_id", "api_usage", ["user_id"])
    op.create_index("ix_api_usage_request_id", "api_usage", ["request_id"], unique=True)
    op.create_index("ix_api_usage_endpoint", "api_usage", ["endpoint"])
    op.create_index("ix_api_usage_api_provider", "api_usage", ["api_provider"])
    op.create_index("ix_api_usage_created_at", "api_usage", ["created_at"])
    op.create_index("idx_api_usage_user_date", "api_usage", ["user_id", "created_at"])
    op.create_index("idx_api_usage_provider_date", "api_usage", ["api_provider", "created_at"])

    # ------------------------------------------------------------------
    # budget_limits
    # ------------------------------------------------------------------
    op.create_table(
        "budget_limits",
        sa.Column(
            "limit_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.user_id"),
            nullable=True,
        ),
        sa.Column("limit_type", sa.String(20), nullable=False),
        sa.Column("limit_scope", sa.String(20), nullable=False),
        sa.Column("limit_amount_usd", sa.Numeric(10, 2), nullable=False),
        sa.Column(
            "current_usage_usd",
            sa.Numeric(10, 2),
            nullable=False,
            server_default="0.00",
        ),
        sa.Column("reset_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.UniqueConstraint("user_id", "limit_type", name="idx_budget_limits_user_type"),
    )
    op.create_index("ix_budget_limits_user_id", "budget_limits", ["user_id"])

    # ------------------------------------------------------------------
    # system_config
    # ------------------------------------------------------------------
    op.create_table(
        "system_config",
        sa.Column("config_key", sa.String(100), primary_key=True, nullable=False),
        sa.Column("config_value", sa.String(500), nullable=False),
        sa.Column("config_type", sa.String(20), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column("updated_by", sa.String(100), nullable=True),
    )

    # ------------------------------------------------------------------
    # audit_logs
    # ------------------------------------------------------------------
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), autoincrement=True, primary_key=True, nullable=False),
        sa.Column("event_type", sa.String(50), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column("user_agent", sa.String(500), nullable=True),
        sa.Column("event_data", sa.JSON(), nullable=True),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("success", sa.String(10), nullable=False),
    )
    op.create_index("ix_audit_logs_event_type", "audit_logs", ["event_type"])
    op.create_index("ix_audit_logs_user_id", "audit_logs", ["user_id"])
    op.create_index("ix_audit_logs_timestamp", "audit_logs", ["timestamp"])

    # ------------------------------------------------------------------
    # study_packs
    # ------------------------------------------------------------------
    op.create_table(
        "study_packs",
        sa.Column(
            "pack_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            nullable=False,
        ),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("invite_code", sa.String(12), nullable=False, unique=True),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column("current_streak", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("longest_streak", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_active_date", sa.Date(), nullable=True),
    )
    op.create_index("ix_study_packs_invite_code", "study_packs", ["invite_code"], unique=True)
    op.create_index("ix_study_packs_owner_user_id", "study_packs", ["owner_user_id"])

    # ------------------------------------------------------------------
    # pack_memberships
    # ------------------------------------------------------------------
    op.create_table(
        "pack_memberships",
        sa.Column(
            "membership_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            nullable=False,
        ),
        sa.Column(
            "pack_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("study_packs.pack_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(20), nullable=False, server_default="member"),
        sa.Column(
            "joined_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.UniqueConstraint("pack_id", "user_id", name="uq_pack_memberships_pack_user"),
    )
    op.create_index("ix_pack_memberships_pack_id", "pack_memberships", ["pack_id"])
    op.create_index("ix_pack_memberships_user_id", "pack_memberships", ["user_id"])

    # ------------------------------------------------------------------
    # editor_documents
    # ------------------------------------------------------------------
    op.create_table(
        "editor_documents",
        sa.Column(
            "doc_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(200), nullable=False, server_default="Untitled"),
        sa.Column("content_json", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("content_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("word_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("yjs_state", sa.LargeBinary(), nullable=True),
        sa.Column("share_token", sa.String(64), nullable=True, unique=True),
    )
    op.create_index("ix_editor_documents_user_id", "editor_documents", ["user_id"])
    op.create_index(
        "ix_editor_documents_share_token", "editor_documents", ["share_token"], unique=True
    )

    # ------------------------------------------------------------------
    # editor_document_collaborators
    # ------------------------------------------------------------------
    op.create_table(
        "editor_document_collaborators",
        sa.Column(
            "collaborator_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            nullable=False,
        ),
        sa.Column(
            "doc_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("editor_documents.doc_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("permission", sa.String(20), nullable=False, server_default="editor"),
        sa.Column(
            "invited_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.user_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.UniqueConstraint("doc_id", "user_id", name="uq_editor_doc_collaborators_doc_user"),
    )
    op.create_index(
        "ix_editor_document_collaborators_doc_id",
        "editor_document_collaborators",
        ["doc_id"],
    )
    op.create_index(
        "ix_editor_document_collaborators_user_id",
        "editor_document_collaborators",
        ["user_id"],
    )

    # ------------------------------------------------------------------
    # editor_doc_chunks  (embedding column added via raw SQL)
    # ------------------------------------------------------------------
    op.create_table(
        "editor_doc_chunks",
        sa.Column(
            "chunk_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            nullable=False,
        ),
        sa.Column(
            "doc_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("editor_documents.doc_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
    )
    op.execute("ALTER TABLE editor_doc_chunks ADD COLUMN embedding vector(1024)")

    op.create_index("ix_editor_doc_chunks_doc_id", "editor_doc_chunks", ["doc_id"])
    op.create_index("ix_editor_doc_chunks_user_id", "editor_doc_chunks", ["user_id"])


# ---------------------------------------------------------------------------
# Downgrade — drop all tables in reverse dependency order
# ---------------------------------------------------------------------------


def downgrade() -> None:
    # Dependent tables first, then parent tables
    op.drop_table("editor_doc_chunks")
    op.drop_table("editor_document_collaborators")
    op.drop_table("editor_documents")
    op.drop_table("pack_memberships")
    op.drop_table("study_packs")
    op.drop_table("audit_logs")
    op.drop_table("system_config")
    op.drop_table("budget_limits")
    op.drop_table("api_usage")
    op.drop_table("user_preferences")
    op.drop_table("oauth_tokens")
    op.drop_table("chat_messages")
    op.drop_table("chat_sessions")
    op.drop_table("study_sessions")
    op.drop_table("flashcards")
    op.drop_table("chunks")
    op.drop_table("documents")
    op.drop_table("users")
