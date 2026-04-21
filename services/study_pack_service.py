"""Business logic helpers for the study-pack feature."""

from datetime import date, datetime, timedelta, timezone
from typing import Optional
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Session

from models.chat import ChatSession
from models.flashcard import Flashcard
from models.study_pack import PackMembership, StudyPack
from models.user import User


def has_user_studied_on_date(user_id: UUID, target_date: date, db: Session) -> bool:
    """True if the user had a chat session or reviewed a flashcard on target_date (UTC)."""
    chat_exists = (
        db.query(ChatSession.session_id)
        .filter(
            ChatSession.user_id == user_id,
            (
                (func.date(ChatSession.created_at) == target_date)
                | (func.date(ChatSession.last_message_at) == target_date)
            ),
        )
        .limit(1)
        .first()
    ) is not None
    if chat_exists:
        return True
    return (
        db.query(Flashcard.card_id)
        .filter(
            Flashcard.user_id == user_id,
            func.date(Flashcard.last_reviewed_at) == target_date,
        )
        .limit(1)
        .first()
    ) is not None


def has_user_studied_today(user_id: UUID, db: Session) -> bool:
    return has_user_studied_on_date(user_id, datetime.now(timezone.utc).date(), db)


def compute_pack_streak(pack: StudyPack, db: Session) -> tuple[int, int, Optional[date]]:
    """Return (current_streak, longest_streak, last_active_date) for a pack."""
    member_ids = [
        row[0]
        for row in db.query(PackMembership.user_id)
        .filter(PackMembership.pack_id == pack.pack_id)
        .all()
    ]
    if not member_ids:
        return (0, 0, None)

    today = datetime.now(timezone.utc).date()
    current_streak = 0
    longest_streak = 0
    running_streak = 0
    last_active: Optional[date] = None

    for days_ago in range(366):
        check_date = today - timedelta(days=days_ago)
        all_studied = all(has_user_studied_on_date(uid, check_date, db) for uid in member_ids)
        if all_studied:
            running_streak += 1
            if last_active is None:
                last_active = check_date
        else:
            if days_ago == 0:
                running_streak = 0
                continue
            if running_streak > longest_streak:
                longest_streak = running_streak
            if current_streak == 0 and running_streak > 0:
                current_streak = running_streak
            running_streak = 0

    if running_streak > longest_streak:
        longest_streak = running_streak
    if current_streak == 0:
        current_streak = running_streak
    if longest_streak < current_streak:
        longest_streak = current_streak

    return (current_streak, longest_streak, last_active)


def get_membership(pack_id: UUID, user_id: UUID, db: Session) -> Optional[PackMembership]:
    return (
        db.query(PackMembership)
        .filter(PackMembership.pack_id == pack_id, PackMembership.user_id == user_id)
        .first()
    )


def build_member_out(m: PackMembership, db: Session) -> dict:
    """Return a dict matching MemberOut schema fields."""
    user: Optional[User] = m.user
    return {
        "user_id": str(m.user_id),
        "email": user.email if user else "",
        "role": m.role,
        "joined_at": m.joined_at.isoformat() if m.joined_at else "",
        "has_studied_today": has_user_studied_today(m.user_id, db),
    }
