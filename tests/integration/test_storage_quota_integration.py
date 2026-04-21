"""Integration test: storage quota race condition.

Fires two concurrent upload threads against a near-full user quota and asserts
that only one succeeds. This proves the atomic SQL UPDATE + WHERE constraint
prevents double-spending storage.
"""

import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed

import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

pytestmark = pytest.mark.integration

FILE_SIZE = 10 * 1024 * 1024  # 10 MB
STORAGE_LIMIT = FILE_SIZE + 1  # only enough room for one file


def _attempt_upload(engine, user_id: uuid.UUID, file_size: int) -> bool:
    """Return True if the atomic quota update succeeded, False if rejected."""
    Session = sessionmaker(bind=engine)
    with Session() as session:
        result = session.execute(
            text(
                "UPDATE users"
                " SET storage_used = storage_used + :delta"
                " WHERE user_id = :uid"
                "   AND storage_used + :delta <= storage_limit"
            ),
            {"delta": file_size, "uid": str(user_id)},
        )
        session.commit()
        return result.rowcount == 1


@pytest.fixture
def near_full_user(pg_engine):
    """Create a user whose quota has exactly FILE_SIZE bytes remaining."""
    user_id = uuid.uuid4()
    Session = sessionmaker(bind=pg_engine)
    with Session() as session:
        session.execute(
            text(
                "INSERT INTO users"
                " (user_id, email, subscription_tier, storage_used, storage_limit)"
                " VALUES (:uid, :email, 'FREE', 0, :limit)"
            ),
            {
                "uid": str(user_id),
                "email": f"racetest-{user_id}@example.com",
                "limit": STORAGE_LIMIT,
            },
        )
        session.commit()
    yield user_id


def test_concurrent_uploads_only_one_succeeds(pg_engine, near_full_user):
    """Only one of two simultaneous near-limit uploads should consume the quota."""
    user_id = near_full_user

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(_attempt_upload, pg_engine, user_id, FILE_SIZE),
            pool.submit(_attempt_upload, pg_engine, user_id, FILE_SIZE),
        ]
        results = [f.result() for f in as_completed(futures)]

    successes = sum(results)
    assert successes == 1, (
        f"Expected exactly 1 successful upload, got {successes}. "
        "Atomic WHERE constraint is not working."
    )


def test_upload_succeeds_when_within_quota(pg_engine, near_full_user):
    """Single upload within quota should always succeed."""
    user_id = near_full_user
    assert _attempt_upload(pg_engine, user_id, FILE_SIZE) is True


def test_upload_fails_when_quota_exceeded(pg_engine, near_full_user):
    """First upload fills quota; second must be rejected."""
    user_id = near_full_user
    first = _attempt_upload(pg_engine, user_id, FILE_SIZE)
    second = _attempt_upload(pg_engine, user_id, FILE_SIZE)
    assert first is True
    assert second is False
