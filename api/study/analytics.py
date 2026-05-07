"""Analytics, gap, difficulty, experiment, and study-data export endpoints."""

import json as _json
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Response
from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from api.auth import get_current_user
from api.study._analytics_helpers import (
    compute_flashcard_aggregates,
    compute_knowledge_gaps,
    compute_reviews_by_day,
    compute_session_aggregates,
    compute_study_streak,
)
from api.study.schemas import (
    AnalyticsResponse,
    DifficultyResponse,
    ExperimentResultsResponse,
    ExperimentVariantStats,
    GapReportResponse,
    WeakTopicResponse,
)
from models.chat import ChatSession
from models.database import get_db
from models.user import User

logger = logging.getLogger(__name__)

router = APIRouter(tags=["study"])


@router.get("/gaps", response_model=GapReportResponse)
async def get_gap_report(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GapReportResponse:
    """Return a gap report identifying knowledge areas where the user is struggling.

    Analyses SM-2 easiness factors across reviewed flashcards and groups weak
    areas by source document so students know where to focus revision.
    """
    from services.gap_detection import detect_gaps

    report = detect_gaps(user_id=current_user.user_id, db=db)
    return GapReportResponse(
        user_id=report.user_id,
        weak_topics=[
            WeakTopicResponse(
                document_id=t.document_id,
                document_title=t.document_title,
                card_count=t.card_count,
                avg_easiness_factor=t.avg_easiness_factor,
                sample_questions=t.sample_questions,
            )
            for t in report.weak_topics
        ],
        total_cards_analyzed=report.total_cards_analyzed,
        struggling_card_count=report.struggling_card_count,
    )


@router.get("/difficulty", response_model=DifficultyResponse)
async def get_difficulty_level(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DifficultyResponse:
    """Return the computed adaptive difficulty level for the current user.

    Derived from the average SM-2 easiness factor across all reviewed
    flashcards. New users (< 5 reviewed cards) default to INTERMEDIATE.
    """
    from models.flashcard import Flashcard
    from services.adaptive_difficulty import compute_difficulty_level

    row = (
        db.query(
            func.count(Flashcard.card_id).label("reviewed"),
            func.avg(Flashcard.easiness_factor).label("avg_ef"),
        )
        .filter(Flashcard.user_id == current_user.user_id, Flashcard.repetitions > 0)
        .one()
    )
    reviewed = row.reviewed or 0
    avg_ef = round(float(row.avg_ef or 2.5), 2)
    level = compute_difficulty_level(current_user.user_id, db)

    return DifficultyResponse(
        level=level.value,
        avg_easiness_factor=avg_ef,
        reviewed_cards=reviewed,
    )


@router.get("/experiments/results", response_model=ExperimentResultsResponse)
async def get_experiment_results(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExperimentResultsResponse:
    """Return per-strategy chunk metrics for the current user."""
    from models.chunk import Chunk
    from models.document import ChunkingStrategy, Document
    from services.ab_testing import CHUNKING_EXPERIMENT

    strategy_to_variant = {
        ChunkingStrategy.FIXED_SIZE: "fixed_size",
        ChunkingStrategy.SLIDING_WINDOW: "sliding_window",
        ChunkingStrategy.SEMANTIC_PARAGRAPH: "semantic_paragraph",
    }

    variants_stats = []
    for strategy, variant in strategy_to_variant.items():
        row = (
            db.query(
                func.count(func.distinct(Document.document_id)).label("doc_count"),
                func.count(Chunk.chunk_id).label("chunk_count"),
                func.coalesce(func.avg(Chunk.token_count), 0.0).label("avg_tokens"),
            )
            .join(Chunk, Chunk.document_id == Document.document_id)
            .filter(
                Document.user_id == current_user.user_id,
                Document.chunking_strategy == strategy,
            )
            .one()
        )
        variants_stats.append(
            ExperimentVariantStats(
                variant=variant,
                document_count=row.doc_count or 0,
                chunk_count=row.chunk_count or 0,
                avg_token_count=round(float(row.avg_tokens or 0), 2),
            )
        )

    return ExperimentResultsResponse(
        experiment=CHUNKING_EXPERIMENT,
        variants=variants_stats,
    )


@router.get("/analytics", response_model=AnalyticsResponse)
async def get_study_analytics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalyticsResponse:
    """Return aggregate study analytics for the current user.

    Combines flashcard review activity, SM-2 retention distribution, study
    session counts, the rolling study streak, and any detected knowledge
    gaps. Never raises 5xx for missing data - returns zeroed/empty fields.
    """
    now = datetime.now(timezone.utc)
    today_naive = datetime.now(timezone.utc).replace(tzinfo=None)

    reviews_by_day = compute_reviews_by_day(current_user.user_id, db, today_naive)
    retention, total_cards, due_today, avg_ef, review_dates = compute_flashcard_aggregates(
        current_user.user_id, db, today_naive
    )
    total_sessions, total_questions, session_dates = compute_session_aggregates(
        current_user.user_id, db
    )
    study_streak_days = compute_study_streak(session_dates, review_dates, today_naive)
    knowledge_gaps = compute_knowledge_gaps(current_user.user_id, db)

    # Reference `now` to avoid unused-variable lint (kept for potential
    # tz-aware comparisons; all DB datetimes in this codebase are naive UTC).
    _ = now

    return AnalyticsResponse(
        reviews_by_day=reviews_by_day,
        retention_distribution=retention,
        total_cards=total_cards,
        due_today=due_today,
        study_streak_days=study_streak_days,
        avg_easiness_factor=avg_ef,
        total_sessions=total_sessions,
        total_questions=total_questions,
        knowledge_gaps=knowledge_gaps,
    )


@router.get("/export")
async def export_study_data(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Export all study data for the current user as a JSON download.

    Returns a Content-Disposition attachment response containing documents,
    flashcards, study sessions, and chat sessions belonging to the user.
    """
    from models.document import Document
    from models.flashcard import Flashcard
    from models.study_session import StudySession

    def _iso(dt) -> str | None:
        if dt is None:
            return None
        try:
            return dt.isoformat()
        except AttributeError:
            # Fallback for non-datetime objects that somehow slipped through.
            return str(dt)

    def _safe_collect(label: str, rows_fn, row_to_dict):
        # Export-all endpoint: we deliberately swallow per-aggregate errors
        # so one broken table doesn't nuke the whole export. Each failure
        # is logged with a label so ops can pinpoint the bad aggregate.
        try:
            return [row_to_dict(r) for r in rows_fn()]
        except Exception as exc:
            logger.exception("Error exporting %s: %s", label, exc)
            return []

    uid = current_user.user_id

    def _doc_row(d) -> dict:
        ft = d.file_type.value if hasattr(d.file_type, "value") else str(d.file_type)
        ps = (
            d.processing_status.value
            if hasattr(d.processing_status, "value")
            else str(d.processing_status)
        )
        return {
            "id": str(d.document_id),
            "title": d.title,
            "file_type": ft,
            "processing_status": ps,
            "created_at": _iso(d.created_at),
        }

    def _chat_row(cs) -> dict:
        # ``cs.messages`` is a lazy relationship that may fail to load if
        # the parent session was detached mid-export. Treat as 0 messages
        # rather than crash the whole row.
        try:
            msg_count = len(cs.messages) if cs.messages is not None else 0
        except SQLAlchemyError:
            msg_count = 0
        return {
            "id": str(cs.session_id),
            "title": cs.title,
            "created_at": _iso(cs.created_at),
            "message_count": msg_count,
        }

    documents_out = _safe_collect(
        "documents",
        lambda: db.query(Document).filter(Document.user_id == uid).all(),
        _doc_row,
    )
    flashcards_out = _safe_collect(
        "flashcards",
        lambda: db.query(Flashcard).filter(Flashcard.user_id == uid).all(),
        lambda f: {
            "id": str(f.card_id),
            "question": f.question,
            "answer": f.answer,
            "easiness_factor": float(f.easiness_factor or 0.0),
            "interval": int(f.interval or 0),
            "next_review_time": _iso(f.next_review_time),
        },
    )
    sessions_out = _safe_collect(
        "study sessions",
        lambda: db.query(StudySession).filter(StudySession.user_id == uid).all(),
        lambda s: {
            "id": str(s.session_id),
            "started_at": _iso(s.start_time),
            "ended_at": _iso(s.end_time),
            "questions_asked": int(s.questions_asked or 0),
        },
    )
    chat_sessions_out = _safe_collect(
        "chat sessions",
        lambda: db.query(ChatSession).filter(ChatSession.user_id == uid).all(),
        _chat_row,
    )

    payload = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "user_id": str(current_user.user_id),
        "documents": documents_out,
        "flashcards": flashcards_out,
        "study_sessions": sessions_out,
        "chat_sessions": chat_sessions_out,
    }

    body = _json.dumps(payload, default=str)
    return Response(
        content=body,
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="studyforesight_export.json"'},
    )
