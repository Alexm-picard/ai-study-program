"""
Tests for the /user/preferences endpoints.

GET  /user/preferences — returns defaults on first call (creates a row)
PATCH /user/preferences — persists partial updates
"""

# ---------------------------------------------------------------------------
# GET /user/preferences
# ---------------------------------------------------------------------------


def test_get_preferences_returns_200(client):
    response = client.get("/user/preferences")
    assert response.status_code == 200


def test_get_preferences_returns_defaults_on_first_call(client):
    response = client.get("/user/preferences")
    assert response.status_code == 200
    data = response.json()
    assert data["daily_flashcards_goal"] == 20
    assert data["daily_study_minutes_goal"] == 30
    assert data["daily_documents_goal"] == 1
    assert data["notifications_enabled"] is True


def test_get_preferences_returns_user_id(client, test_user):
    response = client.get("/user/preferences")
    assert response.status_code == 200
    data = response.json()
    assert "user_id" in data
    assert str(test_user.user_id) in data["user_id"]


def test_get_preferences_idempotent_second_call(client):
    """Calling GET twice should not create duplicate rows."""
    r1 = client.get("/user/preferences")
    r2 = client.get("/user/preferences")
    assert r1.status_code == 200
    assert r2.status_code == 200
    # pref_id should be the same across both calls
    assert r1.json()["pref_id"] == r2.json()["pref_id"]


# ---------------------------------------------------------------------------
# PATCH /user/preferences
# ---------------------------------------------------------------------------


def test_patch_preferences_returns_200(client):
    response = client.patch("/user/preferences", json={"daily_flashcards_goal": 50})
    assert response.status_code == 200


def test_patch_preferences_persists_daily_flashcards_goal(client):
    client.patch("/user/preferences", json={"daily_flashcards_goal": 50})
    response = client.get("/user/preferences")
    assert response.json()["daily_flashcards_goal"] == 50


def test_patch_preferences_persists_study_minutes_goal(client):
    client.patch("/user/preferences", json={"daily_study_minutes_goal": 90})
    response = client.get("/user/preferences")
    assert response.json()["daily_study_minutes_goal"] == 90


def test_patch_preferences_persists_notifications_disabled(client):
    client.patch("/user/preferences", json={"notifications_enabled": False})
    response = client.get("/user/preferences")
    assert response.json()["notifications_enabled"] is False


def test_patch_preferences_only_updates_provided_fields(client):
    # Set an initial state
    client.patch(
        "/user/preferences",
        json={"daily_flashcards_goal": 40, "daily_study_minutes_goal": 45},
    )
    # Now only update one field
    client.patch("/user/preferences", json={"daily_flashcards_goal": 60})

    response = client.get("/user/preferences")
    data = response.json()
    assert data["daily_flashcards_goal"] == 60
    assert data["daily_study_minutes_goal"] == 45  # unchanged


def test_patch_preferences_rejects_out_of_range_flashcard_goal(client):
    # daily_flashcards_goal must be 1-500
    response = client.patch("/user/preferences", json={"daily_flashcards_goal": 0})
    assert response.status_code == 422

    response = client.patch("/user/preferences", json={"daily_flashcards_goal": 501})
    assert response.status_code == 422


def test_patch_preferences_rejects_out_of_range_study_minutes(client):
    # daily_study_minutes_goal must be 5-480
    response = client.patch("/user/preferences", json={"daily_study_minutes_goal": 4})
    assert response.status_code == 422

    response = client.patch("/user/preferences", json={"daily_study_minutes_goal": 481})
    assert response.status_code == 422


def test_patch_preferences_creates_row_if_not_exists(client):
    """PATCH should auto-create default preferences if not yet created."""
    response = client.patch(
        "/user/preferences",
        json={"daily_documents_goal": 5},
    )
    assert response.status_code == 200
    assert response.json()["daily_documents_goal"] == 5


# ---------------------------------------------------------------------------
# Error paths — 500 responses (lines 64-71, 113-120)
# ---------------------------------------------------------------------------


def test_get_preferences_returns_500_when_db_raises(client):
    # The handler narrowed its except to SQLAlchemyError — use a real DB
    # error class so the test still covers the 500 path.
    from unittest.mock import patch

    from sqlalchemy.exc import OperationalError

    db_err = OperationalError("SELECT 1", {}, Exception("DB down"))
    with patch("api.preferences._get_or_create_preferences", side_effect=db_err):
        response = client.get("/user/preferences")

    assert response.status_code == 500
    assert "Failed to retrieve preferences" in response.json()["detail"]


def test_patch_preferences_returns_500_when_db_raises(client):
    from unittest.mock import patch

    from sqlalchemy.exc import OperationalError

    db_err = OperationalError("SELECT 1", {}, Exception("DB down"))
    with patch("api.preferences._get_or_create_preferences", side_effect=db_err):
        response = client.patch("/user/preferences", json={"daily_flashcards_goal": 30})

    assert response.status_code == 500
    assert "Failed to update preferences" in response.json()["detail"]
