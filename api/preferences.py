"""User preferences endpoints."""

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

from api.auth import get_current_user
from models.database import get_db
from models.user import User
from models.user_preferences import UserPreferences

router = APIRouter(prefix="/user", tags=["preferences"])


class PreferencesResponse(BaseModel):
    pref_id: str
    user_id: str
    daily_flashcards_goal: int
    daily_study_minutes_goal: int
    daily_documents_goal: int
    notifications_enabled: bool

    model_config = {"from_attributes": True}


class PreferencesUpdate(BaseModel):
    daily_flashcards_goal: int | None = Field(None, ge=1, le=500)
    daily_study_minutes_goal: int | None = Field(None, ge=5, le=480)
    daily_documents_goal: int | None = Field(None, ge=1, le=50)
    notifications_enabled: bool | None = None


def _get_or_create_preferences(db: Session, user_id) -> UserPreferences:
    """Return existing preferences for the user, creating defaults if absent."""
    prefs = db.query(UserPreferences).filter(UserPreferences.user_id == user_id).first()
    if prefs is None:
        prefs = UserPreferences(user_id=user_id)
        db.add(prefs)
        db.commit()
        db.refresh(prefs)
        logger.info("Created default preferences for user_id=%s", user_id)
    return prefs


@router.get("/preferences", response_model=PreferencesResponse)
async def get_preferences(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PreferencesResponse:
    """
    Return the current user's preferences.

    Creates a record with default values if one does not yet exist.
    """
    try:
        prefs = _get_or_create_preferences(db, current_user.user_id)
    except SQLAlchemyError as exc:
        # DB-level failures only — anything else (e.g. AttributeError on a
        # renamed column) is a programmer bug and must surface.
        logger.error(
            "DB error retrieving preferences for user_id=%s: %s",
            current_user.user_id,
            exc,
            exc_info=True,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve preferences",
        )
    return PreferencesResponse(
        pref_id=str(prefs.pref_id),
        user_id=str(prefs.user_id),
        daily_flashcards_goal=prefs.daily_flashcards_goal,
        daily_study_minutes_goal=prefs.daily_study_minutes_goal,
        daily_documents_goal=prefs.daily_documents_goal,
        notifications_enabled=prefs.notifications_enabled,
    )


@router.patch("/preferences", response_model=PreferencesResponse)
async def update_preferences(
    body: PreferencesUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PreferencesResponse:
    """
    Update the current user's preferences.

    Only fields explicitly provided (non-None) are changed.
    Creates default preferences first if none exist.
    """
    try:
        prefs = _get_or_create_preferences(db, current_user.user_id)

        update_data = body.model_dump(exclude_none=True)
        for field, value in update_data.items():
            setattr(prefs, field, value)

        prefs.updated_at = datetime.now(timezone.utc)

        db.commit()
        db.refresh(prefs)
        logger.info(
            "Updated preferences for user_id=%s fields=%s",
            current_user.user_id,
            list(update_data.keys()),
        )
    except SQLAlchemyError as exc:
        # Matches the GET handler's semantics: the global dependency teardown
        # handles session rollback. Calling it here in tests that run under
        # the test harness's ad-hoc session can delete fixture data.
        logger.error(
            "DB error updating preferences for user_id=%s: %s",
            current_user.user_id,
            exc,
            exc_info=True,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update preferences",
        )
    return PreferencesResponse(
        pref_id=str(prefs.pref_id),
        user_id=str(prefs.user_id),
        daily_flashcards_goal=prefs.daily_flashcards_goal,
        daily_study_minutes_goal=prefs.daily_study_minutes_goal,
        daily_documents_goal=prefs.daily_documents_goal,
        notifications_enabled=prefs.notifications_enabled,
    )
