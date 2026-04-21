"""Tests for api/editor_documents.py endpoints."""

import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_doc(client, title=None):
    body = {}
    if title:
        body["title"] = title
    return client.post("/editor-docs/", json=body)


def _add_user(db_session, email=None):
    from models.user import SubscriptionTier, User

    u = User(
        user_id=uuid.uuid4(),
        clerk_user_id=f"clerk_{uuid.uuid4().hex[:8]}",
        email=email or f"{uuid.uuid4().hex[:6]}@test.com",
        subscription_tier=SubscriptionTier.FREE,
        storage_used=0,
        storage_limit=1024 * 1024,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(u)
    db_session.commit()
    return u


def _add_collab(db_session, doc_id, user_id, permission="editor", invited_by=None):
    from models.editor_document_collaborator import EditorDocumentCollaborator

    c = EditorDocumentCollaborator(
        doc_id=doc_id,
        user_id=user_id,
        permission=permission,
        invited_by_user_id=invited_by,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(c)
    db_session.commit()
    return c


# ---------------------------------------------------------------------------
# POST /editor-docs/ — create
# ---------------------------------------------------------------------------


def test_create_editor_doc_returns_201(client):
    res = _make_doc(client)
    assert res.status_code == 201
    data = res.json()
    assert "doc_id" in data
    assert data["title"] == "Untitled"
    assert data["my_permission"] == "owner"


def test_create_editor_doc_with_title(client):
    res = _make_doc(client, title="My Essay")
    assert res.status_code == 201
    assert res.json()["title"] == "My Essay"


# ---------------------------------------------------------------------------
# GET /editor-docs/ — list
# ---------------------------------------------------------------------------


def test_list_editor_docs_empty(client):
    res = client.get("/editor-docs/")
    assert res.status_code == 200
    assert res.json() == []


def test_list_editor_docs_returns_owned(client):
    _make_doc(client, "Doc A")
    _make_doc(client, "Doc B")
    res = client.get("/editor-docs/")
    assert res.status_code == 200
    titles = {d["title"] for d in res.json()}
    assert "Doc A" in titles
    assert "Doc B" in titles


def test_list_editor_docs_excludes_deleted(client, db_session, test_user):
    from models.editor_document import EditorDocument

    doc = EditorDocument(
        user_id=test_user.user_id,
        title="Deleted",
        content_json={},
        content_text="",
        word_count=0,
        deleted_at=datetime.now(timezone.utc),
    )
    db_session.add(doc)
    db_session.commit()

    res = client.get("/editor-docs/")
    titles = [d["title"] for d in res.json()]
    assert "Deleted" not in titles


def test_list_includes_shared_docs(client, db_session, test_user):
    from models.editor_document import EditorDocument

    other = _add_user(db_session)
    doc = EditorDocument(
        user_id=other.user_id,
        title="Shared With Me",
        content_json={},
        content_text="",
        word_count=0,
    )
    db_session.add(doc)
    db_session.commit()
    _add_collab(db_session, doc.doc_id, test_user.user_id, permission="viewer")

    res = client.get("/editor-docs/")
    titles = [d["title"] for d in res.json()]
    assert "Shared With Me" in titles


# ---------------------------------------------------------------------------
# GET /editor-docs/{doc_id} — fetch
# ---------------------------------------------------------------------------


def test_get_editor_doc_returns_200(client):
    create_res = _make_doc(client, "Fetch Me")
    doc_id = create_res.json()["doc_id"]

    res = client.get(f"/editor-docs/{doc_id}")
    assert res.status_code == 200
    assert res.json()["doc_id"] == doc_id


def test_get_editor_doc_returns_404_for_unknown(client):
    res = client.get(f"/editor-docs/{uuid.uuid4()}")
    assert res.status_code == 404


def test_get_editor_doc_returns_403_for_no_access(client, db_session, test_user):
    from models.editor_document import EditorDocument

    other = _add_user(db_session)
    doc = EditorDocument(
        user_id=other.user_id,
        title="Private",
        content_json={},
        content_text="",
        word_count=0,
    )
    db_session.add(doc)
    db_session.commit()

    res = client.get(f"/editor-docs/{doc.doc_id}")
    assert res.status_code == 403


def test_get_editor_doc_collab_can_view(client, db_session, test_user):
    from models.editor_document import EditorDocument

    other = _add_user(db_session)
    doc = EditorDocument(
        user_id=other.user_id,
        title="Collab Doc",
        content_json={},
        content_text="",
        word_count=0,
    )
    db_session.add(doc)
    db_session.commit()
    _add_collab(db_session, doc.doc_id, test_user.user_id, permission="viewer")

    res = client.get(f"/editor-docs/{doc.doc_id}")
    assert res.status_code == 200
    assert res.json()["my_permission"] == "viewer"


# ---------------------------------------------------------------------------
# PATCH /editor-docs/{doc_id} — save
# ---------------------------------------------------------------------------


def test_save_editor_doc_updates_title(client):
    doc_id = _make_doc(client).json()["doc_id"]
    res = client.patch(f"/editor-docs/{doc_id}", json={"title": "Updated Title"})
    assert res.status_code == 200
    assert res.json()["title"] == "Updated Title"


def test_save_editor_doc_updates_content(client):
    doc_id = _make_doc(client).json()["doc_id"]
    res = client.patch(
        f"/editor-docs/{doc_id}",
        json={"content_text": "Hello world", "content_json": {"type": "doc"}, "word_count": 2},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["content_text"] == "Hello world"
    assert data["word_count"] == 2


def test_save_editor_doc_viewer_cannot_edit(client, db_session, test_user):
    from models.editor_document import EditorDocument

    other = _add_user(db_session)
    doc = EditorDocument(
        user_id=other.user_id,
        title="Viewer Only",
        content_json={},
        content_text="",
        word_count=0,
    )
    db_session.add(doc)
    db_session.commit()
    _add_collab(db_session, doc.doc_id, test_user.user_id, permission="viewer")

    res = client.patch(f"/editor-docs/{doc.doc_id}", json={"title": "Hacked"})
    assert res.status_code == 403


def test_save_editor_doc_triggers_background_indexing(client):
    """Content change should trigger index_editor_doc as a background task."""
    doc_id = _make_doc(client).json()["doc_id"]

    with patch("api.editor_documents.crud.index_editor_doc") as mock_index:
        res = client.patch(
            f"/editor-docs/{doc_id}",
            json={"content_text": "New content for indexing"},
        )
    assert res.status_code == 200
    # Background tasks are added synchronously in TestClient
    mock_index.assert_called_once()


# ---------------------------------------------------------------------------
# DELETE /editor-docs/{doc_id} — soft delete
# ---------------------------------------------------------------------------


def test_delete_editor_doc_returns_200(client):
    doc_id = _make_doc(client).json()["doc_id"]
    res = client.delete(f"/editor-docs/{doc_id}")
    assert res.status_code == 200


def test_delete_editor_doc_makes_it_invisible(client):
    doc_id = _make_doc(client).json()["doc_id"]
    client.delete(f"/editor-docs/{doc_id}")
    res = client.get(f"/editor-docs/{doc_id}")
    assert res.status_code == 404


def test_delete_editor_doc_non_owner_forbidden(client, db_session, test_user):
    from models.editor_document import EditorDocument

    other = _add_user(db_session)
    doc = EditorDocument(
        user_id=other.user_id,
        title="Cannot Delete",
        content_json={},
        content_text="",
        word_count=0,
    )
    db_session.add(doc)
    db_session.commit()
    _add_collab(db_session, doc.doc_id, test_user.user_id, permission="editor")

    res = client.delete(f"/editor-docs/{doc.doc_id}")
    assert res.status_code == 403


# ---------------------------------------------------------------------------
# POST /editor-docs/{doc_id}/invite — invite collaborator
# ---------------------------------------------------------------------------


def test_invite_collaborator_by_email(client, db_session, test_user):
    doc_id = _make_doc(client).json()["doc_id"]
    invitee = _add_user(db_session, email="invitee@example.com")

    res = client.post(
        f"/editor-docs/{doc_id}/invite",
        json={"email": "invitee@example.com", "permission": "editor"},
    )
    assert res.status_code == 200
    collabs = res.json()["collaborators"]
    collab_emails = [c["email"] for c in collabs]
    assert "invitee@example.com" in collab_emails


def test_invite_collaborator_user_not_found_returns_404(client):
    doc_id = _make_doc(client).json()["doc_id"]
    res = client.post(
        f"/editor-docs/{doc_id}/invite",
        json={"email": "nobody@example.com", "permission": "viewer"},
    )
    assert res.status_code == 404


def test_invite_self_returns_400(client, test_user):
    doc_id = _make_doc(client).json()["doc_id"]
    res = client.post(
        f"/editor-docs/{doc_id}/invite",
        json={"email": test_user.email, "permission": "editor"},
    )
    assert res.status_code == 400


def test_invite_non_owner_returns_403(client, db_session, test_user):
    from models.editor_document import EditorDocument

    other = _add_user(db_session)
    doc = EditorDocument(
        user_id=other.user_id,
        title="Not Mine",
        content_json={},
        content_text="",
        word_count=0,
    )
    db_session.add(doc)
    db_session.commit()
    _add_collab(db_session, doc.doc_id, test_user.user_id, permission="editor")

    third = _add_user(db_session, email="third@example.com")
    res = client.post(
        f"/editor-docs/{doc.doc_id}/invite",
        json={"email": "third@example.com", "permission": "viewer"},
    )
    assert res.status_code == 403


def test_invite_updates_existing_permission(client, db_session, test_user):
    """Re-inviting an existing collaborator updates their permission."""
    doc_id = _make_doc(client).json()["doc_id"]
    invitee = _add_user(db_session, email="update@example.com")
    _add_collab(db_session, uuid.UUID(doc_id), invitee.user_id, permission="viewer")

    res = client.post(
        f"/editor-docs/{doc_id}/invite",
        json={"email": "update@example.com", "permission": "editor"},
    )
    assert res.status_code == 200
    for c in res.json()["collaborators"]:
        if c["email"] == "update@example.com":
            assert c["permission"] == "editor"


# ---------------------------------------------------------------------------
# DELETE /editor-docs/{doc_id}/collaborators/{user_id} — remove collaborator
# ---------------------------------------------------------------------------


def test_remove_collaborator_as_owner(client, db_session, test_user):
    doc_id = _make_doc(client).json()["doc_id"]
    collab_user = _add_user(db_session, email="collab@example.com")
    _add_collab(db_session, uuid.UUID(doc_id), collab_user.user_id, permission="editor")

    res = client.delete(f"/editor-docs/{doc_id}/collaborators/{collab_user.user_id}")
    assert res.status_code == 200


def test_remove_collaborator_not_found_returns_404(client):
    doc_id = _make_doc(client).json()["doc_id"]
    res = client.delete(f"/editor-docs/{doc_id}/collaborators/{uuid.uuid4()}")
    assert res.status_code == 404


def test_collab_can_remove_themselves(client, db_session, test_user):
    from models.editor_document import EditorDocument

    other = _add_user(db_session)
    doc = EditorDocument(
        user_id=other.user_id,
        title="Shared",
        content_json={},
        content_text="",
        word_count=0,
    )
    db_session.add(doc)
    db_session.commit()
    _add_collab(db_session, doc.doc_id, test_user.user_id, permission="editor")

    res = client.delete(f"/editor-docs/{doc.doc_id}/collaborators/{test_user.user_id}")
    assert res.status_code == 200


# ---------------------------------------------------------------------------
# PATCH /editor-docs/{doc_id}/collaborators/{user_id} — update permission
# ---------------------------------------------------------------------------


def test_update_collaborator_permission(client, db_session, test_user):
    doc_id = _make_doc(client).json()["doc_id"]
    collab_user = _add_user(db_session)
    _add_collab(db_session, uuid.UUID(doc_id), collab_user.user_id, permission="viewer")

    res = client.patch(
        f"/editor-docs/{doc_id}/collaborators/{collab_user.user_id}",
        json={"permission": "editor"},
    )
    assert res.status_code == 200
    for c in res.json()["collaborators"]:
        if c["user_id"] == str(collab_user.user_id):
            assert c["permission"] == "editor"


def test_update_collaborator_permission_not_found(client):
    doc_id = _make_doc(client).json()["doc_id"]
    res = client.patch(
        f"/editor-docs/{doc_id}/collaborators/{uuid.uuid4()}",
        json={"permission": "editor"},
    )
    assert res.status_code == 404


def test_update_permission_non_owner_returns_403(client, db_session, test_user):
    from models.editor_document import EditorDocument

    other = _add_user(db_session)
    doc = EditorDocument(
        user_id=other.user_id,
        title="Other Doc",
        content_json={},
        content_text="",
        word_count=0,
    )
    db_session.add(doc)
    db_session.commit()
    _add_collab(db_session, doc.doc_id, test_user.user_id, permission="editor")

    third = _add_user(db_session)
    _add_collab(db_session, doc.doc_id, third.user_id, permission="viewer")

    res = client.patch(
        f"/editor-docs/{doc.doc_id}/collaborators/{third.user_id}",
        json={"permission": "editor"},
    )
    assert res.status_code == 403


# ---------------------------------------------------------------------------
# Share link endpoints
# ---------------------------------------------------------------------------


def test_generate_share_link_returns_token(client):
    doc_id = _make_doc(client).json()["doc_id"]
    res = client.post(f"/editor-docs/{doc_id}/share-link")
    assert res.status_code == 200
    data = res.json()
    assert "share_token" in data
    assert data["doc_id"] == doc_id


def test_generate_share_link_idempotent(client):
    """Calling generate twice returns the same token."""
    doc_id = _make_doc(client).json()["doc_id"]
    token1 = client.post(f"/editor-docs/{doc_id}/share-link").json()["share_token"]
    token2 = client.post(f"/editor-docs/{doc_id}/share-link").json()["share_token"]
    assert token1 == token2


def test_revoke_share_link(client):
    doc_id = _make_doc(client).json()["doc_id"]
    client.post(f"/editor-docs/{doc_id}/share-link")
    res = client.delete(f"/editor-docs/{doc_id}/share-link")
    assert res.status_code == 200


def test_get_doc_by_share_token(client, db_session, test_user):
    from models.editor_document import EditorDocument

    other = _add_user(db_session)
    doc = EditorDocument(
        user_id=other.user_id,
        title="Shared Doc",
        content_json={},
        content_text="",
        word_count=0,
        share_token="tok_abc123",
    )
    db_session.add(doc)
    db_session.commit()

    res = client.get("/editor-docs/by-token/tok_abc123")
    assert res.status_code == 200
    assert res.json()["title"] == "Shared Doc"
    assert res.json()["my_permission"] == "viewer"


def test_get_doc_by_share_token_invalid(client):
    res = client.get("/editor-docs/by-token/INVALID_TOKEN_999")
    assert res.status_code == 404


def test_get_doc_by_share_token_owner_sees_owner_permission(client, db_session, test_user):
    from models.editor_document import EditorDocument

    doc = EditorDocument(
        user_id=test_user.user_id,
        title="Own Shared",
        content_json={},
        content_text="",
        word_count=0,
        share_token="tok_owner123",
    )
    db_session.add(doc)
    db_session.commit()

    res = client.get("/editor-docs/by-token/tok_owner123")
    assert res.status_code == 200
    assert res.json()["my_permission"] == "owner"


# ---------------------------------------------------------------------------
# POST /editor-docs/{doc_id}/coach — AI coach
# ---------------------------------------------------------------------------


def test_coach_returns_reply(client):
    doc_id = _make_doc(client).json()["doc_id"]

    mock_llm = MagicMock()
    mock_llm.generate_response = AsyncMock(return_value="Great idea! Here are some questions...")

    with patch("api.editor_documents.coach.get_llm_service", return_value=mock_llm):
        res = client.post(
            f"/editor-docs/{doc_id}/coach",
            json={"message": "How should I structure my essay?"},
        )
    assert res.status_code == 200
    data = res.json()
    assert "reply" in data
    assert "suggestions" in data


def test_coach_extracts_bullet_suggestions(client):
    doc_id = _make_doc(client).json()["doc_id"]

    mock_llm = MagicMock()
    mock_llm.generate_response = AsyncMock(
        return_value="Here are ideas:\n- First idea\n- Second idea\n- Third idea"
    )

    with patch("api.editor_documents.coach.get_llm_service", return_value=mock_llm):
        res = client.post(
            f"/editor-docs/{doc_id}/coach",
            json={"message": "Give me ideas"},
        )
    assert res.status_code == 200
    suggestions = res.json()["suggestions"]
    assert len(suggestions) >= 1


def test_coach_with_selection(client):
    doc_id = _make_doc(client).json()["doc_id"]

    mock_llm = MagicMock()
    mock_llm.generate_response = AsyncMock(return_value="Good point!")

    with patch("api.editor_documents.coach.get_llm_service", return_value=mock_llm):
        res = client.post(
            f"/editor-docs/{doc_id}/coach",
            json={"message": "What do you think?", "selection": "The mitochondria..."},
        )
    assert res.status_code == 200


def test_coach_with_conversation_history(client):
    doc_id = _make_doc(client).json()["doc_id"]

    mock_llm = MagicMock()
    mock_llm.generate_response = AsyncMock(return_value="Follow-up answer")

    with patch("api.editor_documents.coach.get_llm_service", return_value=mock_llm):
        res = client.post(
            f"/editor-docs/{doc_id}/coach",
            json={
                "message": "Follow up question",
                "conversation_history": [
                    {"role": "user", "content": "First question"},
                    {"role": "assistant", "content": "First answer"},
                ],
            },
        )
    assert res.status_code == 200


def test_coach_llm_failure_returns_503(client):
    doc_id = _make_doc(client).json()["doc_id"]

    mock_llm = MagicMock()
    mock_llm.generate_response = AsyncMock(side_effect=Exception("LLM down"))

    with patch("api.editor_documents.coach.get_llm_service", return_value=mock_llm):
        res = client.post(
            f"/editor-docs/{doc_id}/coach",
            json={"message": "Help me"},
        )
    assert res.status_code == 503


def test_coach_returns_404_for_unknown_doc(client):
    mock_llm = MagicMock()
    mock_llm.generate_response = AsyncMock(return_value="reply")

    with patch("api.editor_documents.coach.get_llm_service", return_value=mock_llm):
        res = client.post(
            f"/editor-docs/{uuid.uuid4()}/coach",
            json={"message": "Help me"},
        )
    assert res.status_code == 404
