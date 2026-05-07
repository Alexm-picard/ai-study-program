"""Tests for services.repositories.UserRepository."""

from uuid import uuid4

from models.user import SubscriptionTier, User
from services.repositories import UserRepository


def _make_user(email: str, clerk_user_id: str | None = None) -> User:
    return User(
        user_id=uuid4(),
        clerk_user_id=clerk_user_id or f"clerk_{uuid4().hex[:8]}",
        email=email,
        subscription_tier=SubscriptionTier.FREE,
        storage_used=0,
        storage_limit=1_000_000,
    )


def test_get_by_id_returns_user_when_exists(db_session, test_user):
    repo = UserRepository(db_session)
    found = repo.get_by_id(test_user.user_id)
    assert found is not None
    assert found.user_id == test_user.user_id


def test_get_by_id_returns_none_for_missing_id(db_session):
    repo = UserRepository(db_session)
    assert repo.get_by_id(uuid4()) is None


def test_get_by_clerk_id_returns_user_when_exists(db_session, test_user):
    repo = UserRepository(db_session)
    found = repo.get_by_clerk_id(test_user.clerk_user_id)
    assert found is not None
    assert found.user_id == test_user.user_id


def test_get_by_clerk_id_returns_none_for_missing(db_session):
    repo = UserRepository(db_session)
    assert repo.get_by_clerk_id("clerk_does_not_exist") is None


def test_get_by_email_returns_user_when_exists(db_session, test_user):
    repo = UserRepository(db_session)
    found = repo.get_by_email(test_user.email)
    assert found is not None
    assert found.email == test_user.email


def test_get_by_email_is_case_sensitive(db_session, test_user):
    # Contract: email is normalised at write time so lookup is case-sensitive.
    # Matches the Clerk webhook's lowercase storage convention.
    repo = UserRepository(db_session)
    assert repo.get_by_email(test_user.email.upper()) is None


def test_save_persists_new_user(db_session):
    repo = UserRepository(db_session)
    u = _make_user(email="fresh@example.com")
    returned = repo.save(u)
    assert returned.user_id == u.user_id
    assert repo.get_by_id(u.user_id) is not None


def test_delete_removes_user(db_session):
    repo = UserRepository(db_session)
    u = repo.save(_make_user(email="gone@example.com"))
    repo.delete(u)
    assert repo.get_by_id(u.user_id) is None
