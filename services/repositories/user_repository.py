"""Repository for the User aggregate.

The User record bridges Clerk (string ``clerk_user_id``) and the internal
UUID PK (``user_id``). Most reads go through ``get_by_clerk_id`` in the
auth hot path; the other methods cover admin / export / account-deletion
flows that shouldn't reach into ORM directly.
"""

from uuid import UUID

from sqlalchemy.orm import Session

from models.user import User


class UserRepository:
    """Data-access boundary for user records."""

    def __init__(self, db: Session) -> None:
        self._db = db

    # ------------------------------------------------------------------ #
    # Lookups                                                             #
    # ------------------------------------------------------------------ #

    def get_by_id(self, user_id: UUID) -> User | None:
        """Look up a user by their internal UUID. None if not found."""
        return self._db.query(User).filter(User.user_id == user_id).first()

    def get_by_clerk_id(self, clerk_user_id: str) -> User | None:
        """Auth-path lookup. Called on every authenticated request via
        ``api.auth.get_current_user`` — keep this query indexed and cheap.
        """
        return self._db.query(User).filter(User.clerk_user_id == clerk_user_id).first()

    def get_by_email(self, email: str) -> User | None:
        """Look up a user by email.

        Case-sensitive by design: emails are normalised to lowercase at
        write time by the Clerk webhook handler.
        """
        return self._db.query(User).filter(User.email == email).first()

    # ------------------------------------------------------------------ #
    # Writes                                                              #
    # ------------------------------------------------------------------ #

    def save(self, user: User) -> User:
        """Insert or update ``user`` and flush."""
        self._db.add(user)
        self._db.flush()
        return user

    def soft_delete(self, user: User) -> None:
        """Mark the account for deletion without freeing the row.

        Actual deletion is handled asynchronously (GDPR grace window).
        Callers that want immediate purge use :meth:`delete` instead.
        """
        from datetime import datetime, timezone

        # mypy sees ``user.deleted_at`` as ``Column[datetime]`` from the
        # SQLAlchemy descriptor protocol; at runtime the assignment goes
        # through the instrumented attribute and ``datetime`` is correct.
        user.deleted_at = datetime.now(timezone.utc)  # type: ignore[assignment]
        self._db.flush()

    def delete(self, user: User) -> None:
        """Hard-delete the user row. Most callers want :meth:`soft_delete` instead."""
        self._db.delete(user)
        self._db.flush()
