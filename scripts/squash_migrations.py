"""squash_migrations.py — one-time script to mark the baseline migration as applied.

Run this script on any existing database that already has some or all of the
26 original migrations applied.  It replaces whatever revisions are currently
recorded in alembic_version with the single baseline revision "0001_baseline",
allowing Alembic to treat the database as fully up-to-date.

Usage:
    DIRECT_DATABASE_URL=postgresql://... python scripts/squash_migrations.py

The script is idempotent: if the baseline is already the only recorded revision
it prints a message and exits without making any changes.
"""

import os
import sys


def main() -> None:
    direct_url = os.environ.get("DIRECT_DATABASE_URL")
    if not direct_url:
        print("ERROR: DIRECT_DATABASE_URL environment variable is not set.", file=sys.stderr)
        sys.exit(1)

    try:
        import sqlalchemy as sa
    except ImportError:
        print("ERROR: sqlalchemy is not installed.", file=sys.stderr)
        sys.exit(1)

    engine = sa.create_engine(direct_url, poolclass=sa.pool.NullPool)
    baseline_revision = "0001_baseline"

    with engine.connect() as conn:
        # Check whether alembic_version table exists
        result = conn.execute(
            sa.text(
                "SELECT EXISTS ("
                "  SELECT 1 FROM information_schema.tables"
                "  WHERE table_schema = 'public'"
                "  AND table_name = 'alembic_version'"
                ")"
            )
        )
        table_exists = result.scalar()

        if not table_exists:
            print("alembic_version table does not exist — this looks like a fresh database.")
            print("No squash needed; run 'alembic upgrade head' to apply the baseline migration.")
            return

        # Fetch current revisions
        rows = conn.execute(sa.text("SELECT version_num FROM alembic_version")).fetchall()
        current_revisions = [row[0] for row in rows]

        if current_revisions == [baseline_revision]:
            print(f"alembic_version already contains only '{baseline_revision}' — nothing to do.")
            return

        print(f"Current revisions in alembic_version: {current_revisions}")

        if not current_revisions:
            print("alembic_version table is empty — inserting baseline revision.")
            conn.execute(
                sa.text("INSERT INTO alembic_version (version_num) VALUES (:rev)"),
                {"rev": baseline_revision},
            )
            conn.commit()
            print(f"Inserted '{baseline_revision}' into alembic_version.")
            return

        # Replace all existing revisions with the single baseline revision.
        #
        # In SQLAlchemy 2.x ``engine.connect()`` auto-begins a transaction on
        # the first ``execute()`` call, so the earlier SELECT already opened
        # one. Nesting a ``with conn.begin():`` block on top of that raises
        # InvalidRequestError. We just issue the two statements on the
        # existing implicit transaction and commit once at the end — same
        # atomicity guarantee, no driver-layer conflict.
        print(f"Replacing {len(current_revisions)} revision(s) with '{baseline_revision}'...")
        conn.execute(sa.text("TRUNCATE TABLE alembic_version"))
        conn.execute(
            sa.text("INSERT INTO alembic_version (version_num) VALUES (:rev)"),
            {"rev": baseline_revision},
        )
        conn.commit()

        print(
            f"Done. alembic_version now contains only '{baseline_revision}'.\n"
            "Run 'alembic upgrade head' to verify the database is up to date."
        )


if __name__ == "__main__":
    main()
