"""Flashcard endpoints: due list, review, create, and FSRS/Anki export."""

import json as _json
import logging

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from api import study as _study_pkg
from api.auth import get_current_user
from api.security import sanitize_display_text
from api.study.schemas import (
    CreateFlashcardRequest,
    CreateFlashcardResponse,
    DueCardsResponse,
    FlashcardResponse,
    ReviewRequest,
    ReviewResponse,
)
from models.database import get_db
from models.user import User
from services.analytics import (
    track_flashcard_created,
    track_flashcard_reviewed,
    track_flashcards_exported,
)
from services.idempotency import get_idempotency_service
from services.study_session_service import get_study_session_service

logger = logging.getLogger(__name__)

router = APIRouter(tags=["study"])


@router.get("/flashcards/due", response_model=DueCardsResponse)
async def get_due_flashcards(
    limit: int = 20,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DueCardsResponse:
    """Get flashcards due for review."""
    if limit < 1 or limit > 100:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Limit must be between 1 and 100",
        )

    flashcard_service = _study_pkg.get_flashcard_service(db)
    try:
        due_cards = flashcard_service.get_due_cards(user_id=current_user.user_id, limit=limit)
        cards = [
            FlashcardResponse(
                card_id=str(card.card_id),
                question=card.question,
                answer=card.answer,
                easiness_factor=card.easiness_factor,
                interval=card.interval,
                repetitions=card.repetitions,
                next_review_time=card.next_review_time,
            )
            for card in due_cards
        ]
        return DueCardsResponse(cards=cards, total=len(cards))
    except SQLAlchemyError as exc:
        logger.exception("DB error retrieving due cards: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while retrieving flashcards",
        )


@router.post("/flashcards/review", response_model=ReviewResponse)
async def review_flashcard(
    request: ReviewRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    idempotency_key: str = Header(None, alias="Idempotency-Key"),
) -> ReviewResponse:
    """Submit a flashcard review.

    Clients may include an ``Idempotency-Key`` header (any unique string, e.g.
    a UUID) to guarantee at-most-once processing for 24 hours.  Retrying with
    the same key returns the original response without re-applying the SM-2
    update.
    """
    idem = get_idempotency_service()
    cached = idem.get(idempotency_key, str(current_user.user_id))
    if cached:
        return JSONResponse(status_code=cached["status_code"], content=cached["body"])

    flashcard_service = _study_pkg.get_flashcard_service(db)
    try:
        updated_card = flashcard_service.submit_review(
            card_id=request.card_id,
            user_id=current_user.user_id,
            quality_rating=request.quality_rating,
            response_time=request.response_time,
        )

        session_service = get_study_session_service()
        active_session = session_service.get_or_create_active_session(current_user.user_id, db)
        session_service.record_flashcard_review(active_session, db)

        track_flashcard_reviewed(
            user_id=str(current_user.user_id),
            card_id=request.card_id,
            quality_rating=request.quality_rating,
            new_interval=updated_card.interval,
        )

        due_cards = flashcard_service.get_due_cards(user_id=str(current_user.user_id), limit=1)
        next_card = None
        if due_cards:
            c = due_cards[0]
            next_card = FlashcardResponse(
                card_id=str(c.card_id),
                question=c.question,
                answer=c.answer,
                easiness_factor=c.easiness_factor,
                interval=c.interval,
                repetitions=c.repetitions,
                next_review_time=c.next_review_time,
            )

        response_body = ReviewResponse(
            card_id=str(updated_card.card_id),
            new_interval=updated_card.interval,
            new_easiness_factor=updated_card.easiness_factor,
            next_review_time=updated_card.next_review_time,
            next_card=next_card,
        )
        idem.store(
            idempotency_key, str(current_user.user_id), 200, response_body.model_dump(mode="json")
        )
        return response_body
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except SQLAlchemyError as exc:
        logger.exception("DB error submitting review: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while submitting the review",
        )


@router.post("/flashcards/create", response_model=CreateFlashcardResponse)
async def create_flashcard(
    request: CreateFlashcardRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CreateFlashcardResponse:
    """Create a new flashcard (immediately due for review)."""
    flashcard_service = _study_pkg.get_flashcard_service(db)

    sanitized_question = sanitize_display_text(request.question, max_length=500)
    sanitized_answer = sanitize_display_text(request.answer, max_length=1000)

    if not sanitized_question or not sanitized_answer:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Question and answer must be non-empty",
        )

    # Compute adaptive difficulty adjustment from source chunk embeddings
    from services.spaced_repetition import compute_ef_adjustment

    ef_adjustment = (
        compute_ef_adjustment(request.source_chunk_id, db) if request.source_chunk_id else 0.0
    )

    try:
        card = flashcard_service.create_flashcard(
            user_id=current_user.user_id,
            question=sanitized_question,
            answer=sanitized_answer,
            source_chunk_id=request.source_chunk_id,
            initial_ef_adjustment=ef_adjustment,
        )
        track_flashcard_created(
            user_id=str(current_user.user_id),
            card_id=str(card.card_id),
            has_source_chunk=request.source_chunk_id is not None,
        )
        return CreateFlashcardResponse(
            card_id=str(card.card_id),
            question=card.question,
            answer=card.answer,
            next_review_time=card.next_review_time,
        )
    except SQLAlchemyError as exc:
        logger.exception("DB error creating flashcard: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while creating the flashcard",
        )


@router.get("/flashcards/export")
async def export_flashcards(
    format: str = "fsrs",  # "fsrs" | "anki"
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Export all flashcards in FSRS-compatible JSON or Anki-importable TSV format.

    Formats:
    - ``fsrs`` (default): JSON array in the open FSRS interchange format.
      Each card includes stability, difficulty, and full review log.
      Compatible with Obsidian Spaced Repetition and third-party FSRS tools.
    - ``anki``: Tab-separated values (.tsv) for Anki import via
      File -> Import -> Text file (Fields: Front, Back, Tags).

    SM-2 state (easiness_factor, interval, repetitions) is converted to FSRS
    approximations using ``services.fsrs.sm2_to_fsrs``.  This is a one-way
    lossless-approximate migration - it is not possible to perfectly reconstruct
    FSRS parameters from SM-2 data, but the approximation is suitable for
    bootstrapping a new FSRS scheduler.
    """
    from services.fsrs import card_to_fsrs_json, sm2_to_fsrs

    from models.flashcard import Flashcard

    if format not in ("fsrs", "anki"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="format must be 'fsrs' or 'anki'",
        )

    cards = db.query(Flashcard).filter(Flashcard.user_id == current_user.user_id).all()

    if format == "fsrs":
        output = []
        for card in cards:
            fsrs_card = sm2_to_fsrs(
                easiness_factor=float(card.easiness_factor or 2.5),
                interval=int(card.interval or 1),
                repetitions=int(card.repetitions or 0),
            )
            fsrs_card.reps = int(card.repetitions or 0)
            if card.last_reviewed_at:
                fsrs_card.last_review = card.last_reviewed_at
                fsrs_card.due = card.next_review_time or card.last_reviewed_at
            output.append(
                card_to_fsrs_json(
                    card=fsrs_card,
                    card_id=str(card.card_id),
                    question=card.question,
                    answer=card.answer,
                )
            )
        body = _json.dumps(output, default=str, indent=2)
        track_flashcards_exported(
            user_id=str(current_user.user_id),
            export_format="fsrs",
            card_count=len(cards),
        )
        return Response(
            content=body,
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="studyforesight_fsrs.json"'},
        )

    # Anki TSV format: Front\tBack\tTags
    lines = ["#separator:tab", "#html:false", "#columns:Front\tBack\tTags"]
    for card in cards:
        front = card.question.replace("\t", " ").replace("\n", " ")
        back = card.answer.replace("\t", " ").replace("\n", " ")
        lines.append(f"{front}\t{back}\tstudyforesight")
    body = "\n".join(lines)
    track_flashcards_exported(
        user_id=str(current_user.user_id),
        export_format="anki",
        card_count=len(cards),
    )
    return Response(
        content=body,
        media_type="text/plain",
        headers={"Content-Disposition": 'attachment; filename="studyforesight_anki.tsv"'},
    )
