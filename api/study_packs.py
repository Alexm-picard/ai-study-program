"""Study Pack API endpoints — shared group streak feature."""

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from api.auth import get_current_user
from models.chat import ChatSession
from models.database import get_db
from models.flashcard import Flashcard
from models.study_pack import PackMembership, StudyPack
from models.user import User

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/study-packs", tags=["study-packs"])


# ---------------------------------------------------------------------------
# Pydantic schemas
# ---------------------------------------------------------------------------


class PackCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None


class PackUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = None


class JoinRequest(BaseModel):
    invite_code: str


class MemberOut(BaseModel):
    user_id: str
    email: str
    role: str
    joined_at: str
    has_studied_today: bool


class PackOut(BaseModel):
    pack_id: str
    name: str
    description: Optional[str]
    invite_code: str
    owner_user_id: str
    created_at: str
    current_streak: int
    longest_streak: int
    last_active_date: Optional[str]
    member_count: int
    members: list[MemberOut]
    my_role: str  # 'owner' | 'member'


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _has_user_studied_today(user_id: UUID, db: Session) -> bool:
    """Check whether a user has studied today (UTC)."""
    today = datetime.now(timezone.utc).date()
    return _has_user_studied_on_date(user_id, today, db)


def _has_user_studied_on_date(user_id: UUID, target_date: date, db: Session) -> bool:
    """Check whether a user studied on a specific calendar date (UTC)."""
    # Check ChatSession: created_at or last_message_at falls on target_date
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

    # Check Flashcard: last_reviewed_at falls on target_date
    flashcard_exists = (
        db.query(Flashcard.card_id)
        .filter(
            Flashcard.user_id == user_id,
            func.date(Flashcard.last_reviewed_at) == target_date,
        )
        .limit(1)
        .first()
    ) is not None

    return flashcard_exists


def _compute_pack_streak(pack: StudyPack, db: Session) -> tuple[int, int, Optional[date]]:
    """Compute streak information for a study pack.

    Returns (current_streak, longest_streak, last_active_date).
    """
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

    # Walk backwards from today up to 366 days
    for days_ago in range(366):
        check_date = today - timedelta(days=days_ago)

        # Did ALL members study on this date?
        all_studied = all(_has_user_studied_on_date(uid, check_date, db) for uid in member_ids)

        if all_studied:
            running_streak += 1
            if last_active is None:
                last_active = check_date
        else:
            # If this gap is at the start (days_ago == 0 means today not yet done),
            # allow the streak to start from yesterday
            if days_ago == 0:
                running_streak = 0
                continue
            # End of a streak run — record it
            if running_streak > longest_streak:
                longest_streak = running_streak
            # If we haven't set current_streak yet, this run IS the current streak
            if current_streak == 0 and running_streak > 0:
                current_streak = running_streak
            running_streak = 0
            # Once we've found the current streak and hit a gap, we still need
            # to keep scanning for longest_streak
            if current_streak > 0:
                # Keep scanning for longest
                pass

    # Handle the case where the loop ends while still in a streak run
    if running_streak > longest_streak:
        longest_streak = running_streak
    if current_streak == 0:
        current_streak = running_streak

    if longest_streak < current_streak:
        longest_streak = current_streak

    return (current_streak, longest_streak, last_active)


def _build_pack_out(pack: StudyPack, current_user: User, db: Session) -> PackOut:
    """Build a PackOut response for a given pack."""
    current_streak, longest_streak, last_active = _compute_pack_streak(pack, db)

    memberships = db.query(PackMembership).filter(PackMembership.pack_id == pack.pack_id).all()

    my_role = "member"
    members: list[MemberOut] = []
    for m in memberships:
        user = m.user
        if m.user_id == current_user.user_id:
            my_role = m.role
        members.append(
            MemberOut(
                user_id=str(m.user_id),
                email=user.email if user else "",
                role=m.role,
                joined_at=m.joined_at.isoformat() if m.joined_at else "",
                has_studied_today=_has_user_studied_today(m.user_id, db),
            )
        )

    return PackOut(
        pack_id=str(pack.pack_id),
        name=pack.name,
        description=pack.description,
        invite_code=pack.invite_code,
        owner_user_id=str(pack.owner_user_id),
        created_at=pack.created_at.isoformat() if pack.created_at else "",
        current_streak=current_streak,
        longest_streak=longest_streak,
        last_active_date=last_active.isoformat() if last_active else None,
        member_count=len(members),
        members=members,
        my_role=my_role,
    )


def _get_membership(pack_id: UUID, user_id: UUID, db: Session) -> Optional[PackMembership]:
    """Look up a membership row for a user in a pack."""
    return (
        db.query(PackMembership)
        .filter(
            PackMembership.pack_id == pack_id,
            PackMembership.user_id == user_id,
        )
        .first()
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post("/", response_model=PackOut, status_code=201)
async def create_pack(
    request: PackCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PackOut:
    """Create a new study pack."""
    pack = StudyPack(
        name=request.name,
        description=request.description,
        invite_code=StudyPack.generate_invite_code(),
        owner_user_id=current_user.user_id,
    )
    db.add(pack)
    db.flush()  # Get pack_id before creating membership

    membership = PackMembership(
        pack_id=pack.pack_id,
        user_id=current_user.user_id,
        role="owner",
    )
    db.add(membership)
    db.commit()
    db.refresh(pack)

    return _build_pack_out(pack, current_user, db)


@router.get("/", response_model=list[PackOut])
async def list_packs(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[PackOut]:
    """List all study packs the current user belongs to."""
    packs = (
        db.query(StudyPack)
        .join(PackMembership, PackMembership.pack_id == StudyPack.pack_id)
        .filter(PackMembership.user_id == current_user.user_id)
        .all()
    )

    return [_build_pack_out(p, current_user, db) for p in packs]


@router.get("/{pack_id}", response_model=PackOut)
async def get_pack(
    pack_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PackOut:
    """Get a single study pack detail. Must be a member to view."""
    pack = db.query(StudyPack).filter(StudyPack.pack_id == pack_id).first()
    if not pack:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Study pack not found")

    membership = _get_membership(pack_id, current_user.user_id, db)
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this study pack",
        )

    return _build_pack_out(pack, current_user, db)


@router.post("/join", response_model=PackOut)
async def join_pack(
    request: JoinRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PackOut:
    """Join a study pack by invite code."""
    code = request.invite_code.strip().upper()
    pack = db.query(StudyPack).filter(StudyPack.invite_code == code).first()
    if not pack:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No study pack found with that invite code",
        )

    existing = _get_membership(pack.pack_id, current_user.user_id, db)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You are already a member of this study pack",
        )

    membership = PackMembership(
        pack_id=pack.pack_id,
        user_id=current_user.user_id,
        role="member",
    )
    db.add(membership)
    db.commit()

    return _build_pack_out(pack, current_user, db)


@router.delete("/{pack_id}/leave", status_code=200)
async def leave_pack(
    pack_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Leave a study pack. Owners cannot leave."""
    membership = _get_membership(pack_id, current_user.user_id, db)
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="You are not a member of this study pack",
        )

    if membership.role == "owner":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Owner cannot leave — transfer ownership or delete the pack",
        )

    db.delete(membership)
    db.commit()
    return {"detail": "Successfully left the study pack"}


@router.delete("/{pack_id}", status_code=200)
async def delete_pack(
    pack_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Delete a study pack. Owner only."""
    pack = db.query(StudyPack).filter(StudyPack.pack_id == pack_id).first()
    if not pack:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Study pack not found")

    if pack.owner_user_id != current_user.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the pack owner can delete this study pack",
        )

    db.delete(pack)
    db.commit()
    return {"detail": "Study pack deleted"}


@router.post("/{pack_id}/refresh-streak", response_model=PackOut)
async def refresh_streak(
    pack_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PackOut:
    """Manually refresh streak calculation for a pack. Any member can call this."""
    pack = db.query(StudyPack).filter(StudyPack.pack_id == pack_id).first()
    if not pack:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Study pack not found")

    membership = _get_membership(pack_id, current_user.user_id, db)
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this study pack",
        )

    current_streak, longest_streak, last_active = _compute_pack_streak(pack, db)

    pack.current_streak = current_streak
    pack.longest_streak = longest_streak
    pack.last_active_date = last_active
    db.commit()
    db.refresh(pack)

    return _build_pack_out(pack, current_user, db)


@router.patch("/{pack_id}", response_model=PackOut)
async def update_pack(
    pack_id: UUID,
    request: PackUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PackOut:
    """Update a study pack's name or description. Owner only."""
    pack = db.query(StudyPack).filter(StudyPack.pack_id == pack_id).first()
    if not pack:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Study pack not found")

    if pack.owner_user_id != current_user.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the pack owner can update this study pack",
        )

    if request.name is not None:
        pack.name = request.name
    if request.description is not None:
        pack.description = request.description

    db.commit()
    db.refresh(pack)

    return _build_pack_out(pack, current_user, db)
