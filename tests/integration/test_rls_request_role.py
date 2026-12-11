"""Row-level security as authenticated requests actually experience it.

``test_cross_tenant_rls_matrix.py`` proves the policies work for a restricted
role. This module proves the *application* uses one: requests go through the
real routers and ``SessionLocal`` with ``RLS_DB_ROLE`` set, while the engine
logs in as a role that bypasses RLS, the same shape as Supabase.

It also covers the features that legitimately cross users (shared documents,
share links, study packs), which owner-only policies would break.
"""

import uuid
from datetime import datetime, timezone

import pytest

pytest.importorskip("testcontainers")

from fastapi import Depends  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from api.auth import get_current_user  # noqa: E402
from api.config import settings  # noqa: E402
from api.main import app  # noqa: E402
from models.database import SessionLocal, get_db, rls_bypass, set_rls_user  # noqa: E402
from models.document import Document, FileType, ProcessingStatus  # noqa: E402
from models.editor_document import EditorDocument  # noqa: E402
from models.user import SubscriptionTier, User  # noqa: E402

pytestmark = pytest.mark.integration


@pytest.fixture
def rls_role(monkeypatch):
    monkeypatch.setattr(settings, "rls_db_role", "app_user")


@pytest.fixture
def open_session(pg_engine, rls_role):
    """Factory for app sessions on the containerised Postgres."""
    sessions = []

    def _open(user_id=None):
        session = SessionLocal(bind=pg_engine)
        sessions.append(session)
        if user_id is not None:
            set_rls_user(session, user_id)
        return session

    yield _open
    for session in sessions:
        session.rollback()
        session.close()


@pytest.fixture
def make_user(open_session):
    """Create a user plus one document; returns (user_id, email)."""

    def _make(name):
        db = open_session()
        user_id = uuid.uuid4()
        email = f"{name}-{user_id.hex[:8]}@example.com"
        db.add(
            User(
                user_id=user_id,
                clerk_user_id=f"clerk_{user_id.hex}",
                email=email,
                subscription_tier=SubscriptionTier.FREE,
                storage_used=0,
                storage_limit=1,
                created_at=datetime.now(timezone.utc),
            )
        )
        db.flush()
        db.add(
            Document(
                user_id=user_id,
                title=f"{name}'s notes",
                file_type=FileType.TEXT,
                storage_uri="s://x",
                file_size=1,
                processing_status=ProcessingStatus.COMPLETED,
            )
        )
        db.commit()
        return user_id, email

    return _make


@pytest.fixture
def call(pg_engine, rls_role):
    """Send a request as a given user, through the real routers."""
    acting = {}

    def _db():
        db = SessionLocal(bind=pg_engine)
        try:
            yield db
        finally:
            db.close()

    def _user(db=Depends(get_db)):
        # Same order as api.auth: look the user up unscoped, then scope.
        with rls_bypass(db):
            user = db.query(User).filter(User.user_id == acting["id"]).one()
        set_rls_user(db, user.user_id)
        return user

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_current_user] = _user
    client = TestClient(app, raise_server_exceptions=True)

    def _call(user_id, method, path, **kwargs):
        acting["id"] = user_id
        return client.request(method, path, **kwargs)

    yield _call
    app.dependency_overrides.pop(get_db, None)
    app.dependency_overrides.pop(get_current_user, None)


# ---------------------------------------------------------------------------
# Enforcement
# ---------------------------------------------------------------------------


def test_query_without_user_filter_returns_only_own_rows(open_session, make_user):
    alice, _ = make_user("alice")
    bob, _ = make_user("bob")

    db = open_session(alice)
    owners = {d.user_id for d in db.query(Document).all()}
    assert owners == {alice}
    assert [u.user_id for u in db.query(User).all()] == [alice]
    assert bob not in owners


def test_scope_survives_a_mid_request_commit(open_session, make_user):
    alice, _ = make_user("alice")
    make_user("bob")

    db = open_session(alice)
    db.query(Document).all()
    db.commit()
    assert {d.user_id for d in db.query(Document).all()} == {alice}
    assert db.execute(text("SELECT current_user")).scalar() == "app_user"


def test_cannot_write_rows_owned_by_someone_else(open_session, make_user):
    alice, _ = make_user("alice")
    bob, _ = make_user("bob")

    db = open_session(alice)
    changed = db.execute(
        text("UPDATE documents SET title = 'stolen' WHERE user_id = :bob"), {"bob": str(bob)}
    )
    assert changed.rowcount == 0


def test_bypass_is_confined_to_its_block(open_session, make_user):
    alice, _ = make_user("alice")
    _, bob_email = make_user("bob")

    db = open_session(alice)
    with rls_bypass(db):
        assert db.query(User).filter(User.email == bob_email).count() == 1
    assert db.query(User).filter(User.email == bob_email).count() == 0


def test_bypass_restores_scope_when_the_block_raises(open_session, make_user):
    alice, _ = make_user("alice")
    make_user("bob")

    db = open_session(alice)
    with pytest.raises(RuntimeError), rls_bypass(db):
        raise RuntimeError("boom")
    assert {d.user_id for d in db.query(Document).all()} == {alice}


def test_scope_does_not_leak_to_the_next_session_on_the_connection(open_session, make_user):
    alice, _ = make_user("alice")
    make_user("bob")

    db = open_session(alice)
    db.query(Document).all()
    db.close()
    # An untagged session (worker, webhook) stays on the connecting role.
    worker = open_session()
    assert worker.execute(text("SELECT current_user")).scalar() != "app_user"
    assert len({d.user_id for d in worker.query(Document).all()}) >= 2


def test_role_is_opt_in(open_session, make_user, monkeypatch):
    alice, _ = make_user("alice")
    monkeypatch.setattr(settings, "rls_db_role", "")
    db = open_session(alice)
    assert db.execute(text("SELECT current_user")).scalar() != "app_user"


# ---------------------------------------------------------------------------
# Shared documents
# ---------------------------------------------------------------------------


def _new_doc(call, owner):
    response = call(owner, "POST", "/editor-docs/", json={"title": "Plan"})
    assert response.status_code == 201, response.text
    return response.json()["doc_id"]


def test_shared_document_lifecycle(call, make_user):
    owner, _ = make_user("owner")
    editor, editor_email = make_user("editor")
    viewer, viewer_email = make_user("viewer")
    stranger, _ = make_user("stranger")
    doc = _new_doc(call, owner)

    for email, permission in ((editor_email, "editor"), (viewer_email, "viewer")):
        invited = call(
            owner,
            "POST",
            f"/editor-docs/{doc}/invite",
            json={"email": email, "permission": permission},
        )
        assert invited.status_code == 200, invited.text
    assert {c["email"] for c in invited.json()["collaborators"]} == {editor_email, viewer_email}

    # Collaborators see the document and each other.
    seen = call(viewer, "GET", f"/editor-docs/{doc}")
    assert seen.status_code == 200 and len(seen.json()["collaborators"]) == 2
    assert [d["doc_id"] for d in call(viewer, "GET", "/editor-docs/").json()] == [doc]

    # Editors can save; viewers and strangers can't.
    saved = call(editor, "PATCH", f"/editor-docs/{doc}", json={"title": "Edited"})
    assert saved.status_code == 200 and saved.json()["title"] == "Edited"
    assert call(viewer, "PATCH", f"/editor-docs/{doc}", json={"title": "x"}).status_code == 403
    assert call(stranger, "GET", f"/editor-docs/{doc}").status_code == 404

    # The owner manages access; a collaborator can leave.
    demoted = call(
        owner, "PATCH", f"/editor-docs/{doc}/collaborators/{editor}", json={"permission": "viewer"}
    )
    assert demoted.status_code == 200, demoted.text
    assert call(editor, "PATCH", f"/editor-docs/{doc}", json={"title": "x"}).status_code == 403
    assert call(viewer, "DELETE", f"/editor-docs/{doc}/collaborators/{viewer}").status_code == 200
    assert call(owner, "DELETE", f"/editor-docs/{doc}/collaborators/{editor}").status_code == 200
    assert call(editor, "GET", f"/editor-docs/{doc}").status_code == 404


def test_share_link_grants_access(call, make_user):
    owner, _ = make_user("owner")
    guest, _ = make_user("guest")
    doc = _new_doc(call, owner)
    token = call(owner, "POST", f"/editor-docs/{doc}/share-link").json()["share_token"]

    assert call(guest, "GET", f"/editor-docs/{doc}").status_code == 404
    opened = call(guest, "GET", f"/editor-docs/by-token/{token}")
    assert opened.status_code == 200 and opened.json()["my_permission"] == "viewer"
    assert call(guest, "GET", f"/editor-docs/{doc}").status_code == 200


def test_database_blocks_a_viewer_even_without_the_handler_check(call, open_session, make_user):
    owner, _ = make_user("owner")
    viewer, viewer_email = make_user("viewer")
    doc = _new_doc(call, owner)
    call(
        owner,
        "POST",
        f"/editor-docs/{doc}/invite",
        json={"email": viewer_email, "permission": "viewer"},
    )

    db = open_session(viewer)
    assert db.query(EditorDocument).filter(EditorDocument.doc_id == uuid.UUID(doc)).count() == 1
    updates = {EditorDocument.title: "x"}
    assert db.query(EditorDocument).update(updates, synchronize_session=False) == 0


# ---------------------------------------------------------------------------
# Study packs
# ---------------------------------------------------------------------------


def test_study_pack_lifecycle(call, make_user):
    owner, owner_email = make_user("owner")
    member, member_email = make_user("member")
    stranger, _ = make_user("stranger")

    created = call(owner, "POST", "/study-packs/", json={"name": "Bio"})
    assert created.status_code == 201, created.text
    pack, code = created.json()["pack_id"], created.json()["invite_code"]

    joined = call(member, "POST", "/study-packs/join", json={"invite_code": code})
    assert joined.status_code == 200, joined.text
    assert {m["email"] for m in joined.json()["members"]} == {owner_email, member_email}

    assert call(member, "GET", f"/study-packs/{pack}").json()["member_count"] == 2
    assert call(stranger, "GET", f"/study-packs/{pack}").status_code == 403
    assert call(stranger, "GET", "/study-packs/").json() == []
    assert call(member, "POST", f"/study-packs/{pack}/refresh-streak").status_code == 200
    assert call(owner, "PATCH", f"/study-packs/{pack}", json={"name": "B"}).status_code == 200

    # Deleting a pack removes every member's row, not just the owner's.
    assert call(owner, "DELETE", f"/study-packs/{pack}").status_code == 200
    assert call(member, "GET", "/study-packs/").json() == []


def test_member_can_leave_a_pack(call, make_user):
    owner, _ = make_user("owner")
    member, _ = make_user("member")
    created = call(owner, "POST", "/study-packs/", json={"name": "Bio"}).json()
    call(member, "POST", "/study-packs/join", json={"invite_code": created["invite_code"]})

    assert call(member, "DELETE", f"/study-packs/{created['pack_id']}/leave").status_code == 200
    assert call(owner, "GET", f"/study-packs/{created['pack_id']}").json()["member_count"] == 1
