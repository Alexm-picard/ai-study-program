"""Tests for api/study_packs.py endpoints."""

import uuid
from datetime import datetime, timezone

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _create_pack(client, name="Test Pack", description=None):
    body = {"name": name}
    if description:
        body["description"] = description
    return client.post("/study-packs/", json=body)


def _add_membership(db_session, pack_id, user_id, role="member"):
    from models.study_pack import PackMembership

    m = PackMembership(
        pack_id=pack_id, user_id=user_id, role=role, joined_at=datetime.now(timezone.utc)
    )
    db_session.add(m)
    db_session.commit()
    return m


def _add_second_user(db_session):
    from models.user import SubscriptionTier, User

    u = User(
        user_id=uuid.uuid4(),
        clerk_user_id=f"clerk_{uuid.uuid4().hex[:8]}",
        email=f"{uuid.uuid4().hex[:6]}@test.com",
        subscription_tier=SubscriptionTier.FREE,
        storage_used=0,
        storage_limit=1024 * 1024,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(u)
    db_session.commit()
    return u


# ---------------------------------------------------------------------------
# POST /study-packs/ — create
# ---------------------------------------------------------------------------


def test_create_pack_returns_201(client):
    res = _create_pack(client, "My Pack")
    assert res.status_code == 201
    data = res.json()
    assert data["name"] == "My Pack"
    assert "pack_id" in data
    assert data["my_role"] == "owner"
    assert data["member_count"] == 1


def test_create_pack_with_description(client):
    res = _create_pack(client, "Science", description="Physics and chemistry")
    assert res.status_code == 201
    assert res.json()["description"] == "Physics and chemistry"


def test_create_pack_generates_invite_code(client):
    res = _create_pack(client)
    assert res.status_code == 201
    code = res.json()["invite_code"]
    assert isinstance(code, str)
    assert len(code) >= 6


# ---------------------------------------------------------------------------
# GET /study-packs/ — list
# ---------------------------------------------------------------------------


def test_list_packs_empty_returns_200(client):
    res = client.get("/study-packs/")
    assert res.status_code == 200
    assert res.json() == []


def test_list_packs_returns_user_packs(client):
    _create_pack(client, "Pack A")
    _create_pack(client, "Pack B")
    res = client.get("/study-packs/")
    assert res.status_code == 200
    names = {p["name"] for p in res.json()}
    assert "Pack A" in names
    assert "Pack B" in names


# ---------------------------------------------------------------------------
# GET /study-packs/{pack_id} — detail
# ---------------------------------------------------------------------------


def test_get_pack_returns_200_for_member(client):
    create_res = _create_pack(client, "Detail Pack")
    pack_id = create_res.json()["pack_id"]

    res = client.get(f"/study-packs/{pack_id}")
    assert res.status_code == 200
    assert res.json()["pack_id"] == pack_id


def test_get_pack_returns_404_for_unknown(client):
    res = client.get(f"/study-packs/{uuid.uuid4()}")
    assert res.status_code == 404


def test_get_pack_returns_403_for_non_member(client, db_session, test_user):
    # Create pack via direct DB insert (not owned by test_user)
    from models.study_pack import StudyPack

    other_user = _add_second_user(db_session)
    pack = StudyPack(
        name="Other's Pack",
        invite_code="OTHERX",
        owner_user_id=other_user.user_id,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(pack)
    db_session.flush()
    _add_membership(db_session, pack.pack_id, other_user.user_id, role="owner")
    db_session.commit()

    res = client.get(f"/study-packs/{pack.pack_id}")
    assert res.status_code == 403


# ---------------------------------------------------------------------------
# POST /study-packs/join — join by invite code
# ---------------------------------------------------------------------------


def test_join_pack_returns_200(client, db_session, test_user):
    from models.study_pack import StudyPack

    other_user = _add_second_user(db_session)
    pack = StudyPack(
        name="Join Me",
        invite_code="JOINME",
        owner_user_id=other_user.user_id,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(pack)
    db_session.flush()
    _add_membership(db_session, pack.pack_id, other_user.user_id, role="owner")
    db_session.commit()

    res = client.post("/study-packs/join", json={"invite_code": "JOINME"})
    assert res.status_code == 200
    data = res.json()
    assert data["name"] == "Join Me"
    assert data["my_role"] == "member"


def test_join_pack_case_insensitive_code(client, db_session, test_user):
    from models.study_pack import StudyPack

    other_user = _add_second_user(db_session)
    pack = StudyPack(
        name="Case Pack",
        invite_code="UPPER1",
        owner_user_id=other_user.user_id,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(pack)
    db_session.flush()
    _add_membership(db_session, pack.pack_id, other_user.user_id, role="owner")
    db_session.commit()

    res = client.post("/study-packs/join", json={"invite_code": "upper1"})
    assert res.status_code == 200


def test_join_pack_invalid_code_returns_404(client):
    res = client.post("/study-packs/join", json={"invite_code": "NOPE99"})
    assert res.status_code == 404


def test_join_pack_already_member_returns_400(client):
    # Create a pack as owner → already a member
    create_res = _create_pack(client)
    code = create_res.json()["invite_code"]

    res = client.post("/study-packs/join", json={"invite_code": code})
    assert res.status_code == 400


# ---------------------------------------------------------------------------
# DELETE /study-packs/{pack_id}/leave — leave
# ---------------------------------------------------------------------------


def test_leave_pack_returns_200_for_member(client, db_session, test_user):
    from models.study_pack import StudyPack

    other_user = _add_second_user(db_session)
    pack = StudyPack(
        name="Leave Pack",
        invite_code="LEAVE1",
        owner_user_id=other_user.user_id,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(pack)
    db_session.flush()
    _add_membership(db_session, pack.pack_id, other_user.user_id, role="owner")
    _add_membership(db_session, pack.pack_id, test_user.user_id, role="member")
    db_session.commit()

    res = client.delete(f"/study-packs/{pack.pack_id}/leave")
    assert res.status_code == 200


def test_leave_pack_owner_cannot_leave(client):
    create_res = _create_pack(client, "Own Pack")
    pack_id = create_res.json()["pack_id"]
    res = client.delete(f"/study-packs/{pack_id}/leave")
    assert res.status_code == 400


def test_leave_pack_not_member_returns_404(client):
    res = client.delete(f"/study-packs/{uuid.uuid4()}/leave")
    assert res.status_code == 404


# ---------------------------------------------------------------------------
# DELETE /study-packs/{pack_id} — delete
# ---------------------------------------------------------------------------


def test_delete_pack_returns_200_for_owner(client):
    create_res = _create_pack(client, "Delete Me")
    pack_id = create_res.json()["pack_id"]
    res = client.delete(f"/study-packs/{pack_id}")
    assert res.status_code == 200


def test_delete_pack_returns_404_for_unknown(client):
    res = client.delete(f"/study-packs/{uuid.uuid4()}")
    assert res.status_code == 404


def test_delete_pack_returns_403_for_non_owner(client, db_session, test_user):
    from models.study_pack import StudyPack

    other_user = _add_second_user(db_session)
    pack = StudyPack(
        name="Other Pack",
        invite_code="OTHER2",
        owner_user_id=other_user.user_id,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(pack)
    db_session.flush()
    _add_membership(db_session, pack.pack_id, other_user.user_id, role="owner")
    _add_membership(db_session, pack.pack_id, test_user.user_id, role="member")
    db_session.commit()

    res = client.delete(f"/study-packs/{pack.pack_id}")
    assert res.status_code == 403


# ---------------------------------------------------------------------------
# POST /study-packs/{pack_id}/refresh-streak
# ---------------------------------------------------------------------------


def test_refresh_streak_returns_200_for_member(client):
    create_res = _create_pack(client)
    pack_id = create_res.json()["pack_id"]
    res = client.post(f"/study-packs/{pack_id}/refresh-streak")
    assert res.status_code == 200
    assert "current_streak" in res.json()


def test_refresh_streak_returns_404_for_unknown(client):
    res = client.post(f"/study-packs/{uuid.uuid4()}/refresh-streak")
    assert res.status_code == 404


def test_refresh_streak_returns_403_for_non_member(client, db_session, test_user):
    from models.study_pack import StudyPack

    other_user = _add_second_user(db_session)
    pack = StudyPack(
        name="Other Streak",
        invite_code="STRK12",
        owner_user_id=other_user.user_id,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(pack)
    db_session.commit()

    res = client.post(f"/study-packs/{pack.pack_id}/refresh-streak")
    assert res.status_code == 403


# ---------------------------------------------------------------------------
# PATCH /study-packs/{pack_id} — update
# ---------------------------------------------------------------------------


def test_update_pack_name_returns_200(client):
    create_res = _create_pack(client, "Old Name")
    pack_id = create_res.json()["pack_id"]
    res = client.patch(f"/study-packs/{pack_id}", json={"name": "New Name"})
    assert res.status_code == 200
    assert res.json()["name"] == "New Name"


def test_update_pack_description(client):
    create_res = _create_pack(client)
    pack_id = create_res.json()["pack_id"]
    res = client.patch(f"/study-packs/{pack_id}", json={"description": "Updated desc"})
    assert res.status_code == 200
    assert res.json()["description"] == "Updated desc"


def test_update_pack_returns_404_for_unknown(client):
    res = client.patch(f"/study-packs/{uuid.uuid4()}", json={"name": "X"})
    assert res.status_code == 404


def test_update_pack_returns_403_for_non_owner(client, db_session, test_user):
    from models.study_pack import StudyPack

    other_user = _add_second_user(db_session)
    pack = StudyPack(
        name="Not Mine",
        invite_code="NOTMN1",
        owner_user_id=other_user.user_id,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(pack)
    db_session.flush()
    _add_membership(db_session, pack.pack_id, other_user.user_id, role="owner")
    _add_membership(db_session, pack.pack_id, test_user.user_id, role="member")
    db_session.commit()

    res = client.patch(f"/study-packs/{pack.pack_id}", json={"name": "Hack"})
    assert res.status_code == 403
