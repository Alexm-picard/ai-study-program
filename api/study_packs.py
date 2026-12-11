"""Study Pack API endpoints — shared group streak feature."""

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from api.auth import get_current_user
from models.database import get_db, rls_bypass
from models.study_pack import PackMembership, StudyPack
from models.user import User
from services.study_pack_service import (
    build_member_out,
    compute_pack_streak,
    get_membership,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/study-packs", tags=["study-packs"])


# ---------------------------------------------------------------------------
# Pydantic schemas
# ---------------------------------------------------------------------------


class PackCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: str | None = None


class PackUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=100)
    description: str | None = None


class StudyPackAckResponse(BaseModel):
    """Plain ``{"detail": "..."}`` ack for delete/leave actions."""

    detail: str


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
    description: str | None
    invite_code: str
    owner_user_id: str
    created_at: str
    current_streak: int
    longest_streak: int
    last_active_date: str | None
    member_count: int
    members: list[MemberOut]
    my_role: str


# ---------------------------------------------------------------------------
# Local helper
# ---------------------------------------------------------------------------


def _build_pack_out(pack: StudyPack, current_user: User, db: Session) -> PackOut:
    # Streaks and the member list read other members' activity and emails;
    # callers have already checked membership.
    with rls_bypass(db):
        current_streak, longest_streak, last_active = compute_pack_streak(pack, db)
        memberships = db.query(PackMembership).filter(PackMembership.pack_id == pack.pack_id).all()
        my_role = "member"
        members: list[MemberOut] = []
        for m in memberships:
            if m.user_id == current_user.user_id:
                my_role = m.role
            members.append(MemberOut(**build_member_out(m, db)))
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


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post("/", response_model=PackOut, status_code=201)
async def create_pack(
    request: PackCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PackOut:
    pack = StudyPack(
        name=request.name,
        description=request.description,
        invite_code=StudyPack.generate_invite_code(),
        owner_user_id=current_user.user_id,
    )
    db.add(pack)
    db.flush()
    db.add(PackMembership(pack_id=pack.pack_id, user_id=current_user.user_id, role="owner"))
    db.commit()
    db.refresh(pack)
    return _build_pack_out(pack, current_user, db)


@router.get("/", response_model=list[PackOut])
async def list_packs(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[PackOut]:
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
    pack = db.query(StudyPack).filter(StudyPack.pack_id == pack_id).first()
    if not pack:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Study pack not found")
    if not get_membership(pack_id, current_user.user_id, db):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="You are not a member of this study pack"
        )
    return _build_pack_out(pack, current_user, db)


@router.post("/join", response_model=PackOut)
async def join_pack(
    request: JoinRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PackOut:
    code = request.invite_code.strip().upper()
    pack = db.query(StudyPack).filter(StudyPack.invite_code == code).first()
    if not pack:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No study pack found with that invite code",
        )
    if get_membership(pack.pack_id, current_user.user_id, db):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You are already a member of this study pack",
        )
    db.add(PackMembership(pack_id=pack.pack_id, user_id=current_user.user_id, role="member"))
    db.commit()
    return _build_pack_out(pack, current_user, db)


@router.delete("/{pack_id}/leave", response_model=StudyPackAckResponse, status_code=200)
async def leave_pack(
    pack_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StudyPackAckResponse:
    membership = get_membership(pack_id, current_user.user_id, db)
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="You are not a member of this study pack"
        )
    if membership.role == "owner":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Owner cannot leave — transfer ownership or delete the pack",
        )
    db.delete(membership)
    db.commit()
    return StudyPackAckResponse(detail="Successfully left the study pack")


@router.delete("/{pack_id}", response_model=StudyPackAckResponse, status_code=200)
async def delete_pack(
    pack_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StudyPackAckResponse:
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
    return StudyPackAckResponse(detail="Study pack deleted")


@router.post("/{pack_id}/refresh-streak", response_model=PackOut)
async def refresh_streak(
    pack_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PackOut:
    pack = db.query(StudyPack).filter(StudyPack.pack_id == pack_id).first()
    if not pack:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Study pack not found")
    if not get_membership(pack_id, current_user.user_id, db):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="You are not a member of this study pack"
        )
    with rls_bypass(db):
        current_streak, longest_streak, last_active = compute_pack_streak(pack, db)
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
