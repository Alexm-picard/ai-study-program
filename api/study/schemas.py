"""Pydantic request/response schemas for the study API."""

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field

from services.rag import TutoringMode

# ---------------------------------------------------------------------------
# Query schemas
# ---------------------------------------------------------------------------


class QueryRequest(BaseModel):
    """Study query request."""

    question: str = Field(..., min_length=1, max_length=1000)
    tutoring_mode: Optional[TutoringMode] = TutoringMode.SOCRATIC_QUESTIONING
    # Optional: restrict retrieval to a single document
    document_id: Optional[UUID] = Field(
        None,
        description="Filter context to a specific document (leave empty to search all).",
    )


class ChunkReference(BaseModel):
    """Reference to a source chunk."""

    chunk_id: UUID
    document_id: UUID
    content: str
    chunk_index: int
    similarity: float


class QueryResponse(BaseModel):
    """Study query response."""

    answer: str
    source_chunks: list[ChunkReference]
    follow_up_questions: list[str]
    generated_flashcards: list[dict]
    confidence: float
    cached: bool


# ---------------------------------------------------------------------------
# Flashcard schemas
# ---------------------------------------------------------------------------


class FlashcardResponse(BaseModel):
    card_id: str
    question: str
    answer: str
    easiness_factor: float
    interval: int
    repetitions: int
    next_review_time: datetime


class DueCardsResponse(BaseModel):
    cards: list[FlashcardResponse]
    total: int


class ReviewRequest(BaseModel):
    card_id: str
    quality_rating: int = Field(..., ge=0, le=5)
    # Cap at 1 hour (3600 s) to prevent pathological SM-2 penalty calculations.
    response_time: int = Field(..., gt=0, le=3600)


class ReviewResponse(BaseModel):
    card_id: str
    new_interval: int
    new_easiness_factor: float
    next_review_time: datetime
    next_card: Optional[FlashcardResponse] = None


class CreateFlashcardRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=500)
    answer: str = Field(..., min_length=1, max_length=1000)
    source_chunk_id: Optional[str] = None


class CreateFlashcardResponse(BaseModel):
    card_id: str
    question: str
    answer: str
    next_review_time: datetime


# ---------------------------------------------------------------------------
# Chat schemas
# ---------------------------------------------------------------------------


class ChatSessionCreate(BaseModel):
    # Accept both frontend uppercase ("DIRECT_EXPLANATION") and backend lowercase
    tutoring_mode: Optional[str] = "direct_explanation"
    document_id: Optional[UUID] = None
    title: Optional[str] = Field(None, max_length=255)


class ChatSessionResponse(BaseModel):
    session_id: UUID
    title: str
    tutoring_mode: str
    document_id: Optional[UUID]
    created_at: datetime
    last_message_at: Optional[datetime]
    message_count: int


class ChatMessageResponse(BaseModel):
    message_id: UUID
    role: str
    content: str
    source_chunks: Optional[list[ChunkReference]]
    generated_flashcards: Optional[list[dict]]
    follow_up_questions: Optional[list[str]]
    confidence: Optional[float]
    created_at: datetime


class ChatSessionDetailResponse(BaseModel):
    session_id: UUID
    title: str
    tutoring_mode: str
    document_id: Optional[UUID]
    created_at: datetime
    last_message_at: Optional[datetime]
    messages: list[ChatMessageResponse]


class SendMessageRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=1000)


# ---------------------------------------------------------------------------
# Analytics / gap / difficulty / experiment schemas
# ---------------------------------------------------------------------------


class WeakTopicResponse(BaseModel):
    document_id: str
    document_title: str
    card_count: int
    avg_easiness_factor: float
    sample_questions: list[str]


class GapReportResponse(BaseModel):
    user_id: str
    weak_topics: list[WeakTopicResponse]
    total_cards_analyzed: int
    struggling_card_count: int


class DifficultyResponse(BaseModel):
    level: str  # "beginner" | "intermediate" | "advanced"
    avg_easiness_factor: float
    reviewed_cards: int


class ExperimentVariantStats(BaseModel):
    variant: str
    document_count: int
    chunk_count: int
    avg_token_count: float


class ExperimentResultsResponse(BaseModel):
    experiment: str
    variants: list[ExperimentVariantStats]


class ReviewsByDayEntry(BaseModel):
    date: str
    count: int


class RetentionDistribution(BaseModel):
    easy: int
    medium: int
    hard: int


class AnalyticsResponse(BaseModel):
    reviews_by_day: list[ReviewsByDayEntry]
    retention_distribution: RetentionDistribution
    total_cards: int
    due_today: int
    study_streak_days: int
    avg_easiness_factor: float
    total_sessions: int
    total_questions: int
    knowledge_gaps: list[dict]
