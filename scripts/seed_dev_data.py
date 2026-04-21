"""
Seed the development database with sample data.

Usage:
    python scripts/seed_dev_data.py

Requires DATABASE_URL in the environment or a .env file at the repo root.
The script is idempotent — running it twice will not create duplicate records.
"""

import os
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

# ---------------------------------------------------------------------------
# Allow running from repo root without installing the package
# ---------------------------------------------------------------------------
repo_root = Path(__file__).parent.parent
sys.path.insert(0, str(repo_root))

# Load .env before importing any app code so DATABASE_URL is available
try:
    from dotenv import load_dotenv

    load_dotenv(repo_root / ".env")
except ImportError:
    pass  # python-dotenv is optional; rely on the shell environment

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from models.document import ChunkingStrategy, Document, FileType, ProcessingStatus
from models.flashcard import Flashcard
from models.user import User

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
SEED_CLERK_USER_ID = "user_dev_seed_001"
SEED_EMAIL = "dev@example.com"

SEED_DOCUMENTS = [
    ("Introduction to Machine Learning", FileType.PDF),
    ("Calculus — Limits and Derivatives", FileType.PDF),
    ("World History: The French Revolution", FileType.DOCX),
    ("Python Design Patterns", FileType.TEXT),
    ("Organic Chemistry Lecture Notes (Week 3)", FileType.AUDIO),
]

# 20 flashcards with varying SM-2 ease levels (factor range 1.3 – 3.0)
SEED_FLASHCARDS = [
    (
        "What is supervised learning?",
        "A type of ML where the model trains on labelled input/output pairs.",
        2.5,
        1,
        0,
    ),
    (
        "Define gradient descent.",
        "An optimisation algorithm that iteratively moves parameters in the direction of steepest loss decrease.",
        2.8,
        3,
        2,
    ),
    (
        "What is overfitting?",
        "When a model learns the training data too well, including its noise, and generalises poorly.",
        1.7,
        1,
        4,
    ),
    (
        "State the chain rule.",
        "d/dx[f(g(x))] = f'(g(x)) · g'(x)",
        2.5,
        6,
        5,
    ),
    (
        "What is a derivative?",
        "The instantaneous rate of change of a function with respect to one of its variables.",
        3.0,
        15,
        8,
    ),
    (
        "What triggered the French Revolution?",
        "A combination of financial crisis, social inequality, and Enlightenment ideas.",
        2.2,
        4,
        3,
    ),
    (
        "Who was Robespierre?",
        "A leading figure of the Reign of Terror; he dominated the Committee of Public Safety.",
        1.4,
        1,
        6,
    ),
    (
        "What is the Decorator pattern?",
        "Attaches additional responsibilities to an object dynamically by wrapping it.",
        2.6,
        7,
        4,
    ),
    (
        "Explain the Singleton pattern.",
        "Ensures a class has only one instance and provides a global access point to it.",
        2.9,
        21,
        9,
    ),
    (
        "What is a closure in Python?",
        "A function that captures variables from its enclosing scope even after that scope has exited.",
        1.3,
        1,
        2,
    ),
    (
        "Define SN2 reaction.",
        "A bimolecular nucleophilic substitution where bond breaking and forming happen simultaneously.",
        2.1,
        3,
        3,
    ),
    (
        "What is chirality?",
        "A molecule is chiral if it cannot be superimposed on its mirror image.",
        2.4,
        6,
        4,
    ),
    (
        "What is a confusion matrix?",
        "A table that summarises classification model performance across true/false positives and negatives.",
        2.7,
        10,
        6,
    ),
    (
        "Define precision and recall.",
        "Precision = TP/(TP+FP); Recall = TP/(TP+FN). Precision is exactness, recall is completeness.",
        1.9,
        2,
        5,
    ),
    (
        "What is the limit definition of a derivative?",
        "f'(x) = lim(h→0) [f(x+h) − f(x)] / h",
        2.5,
        14,
        7,
    ),
    (
        "Who declared the Declaration of the Rights of Man?",
        "The French National Constituent Assembly, August 1789.",
        2.3,
        5,
        3,
    ),
    (
        "What is the Observer pattern?",
        "Defines a one-to-many dependency so that when one object changes state, dependents are notified.",
        2.8,
        14,
        7,
    ),
    (
        "Explain Python's GIL.",
        "The Global Interpreter Lock prevents multiple native threads from executing Python bytecode simultaneously.",
        1.6,
        1,
        4,
    ),
    (
        "What is an electrophile?",
        "An electron-deficient species that accepts an electron pair from a nucleophile.",
        2.5,
        7,
        4,
    ),
    (
        "Define F1 score.",
        "Harmonic mean of precision and recall: 2 · (precision · recall) / (precision + recall).",
        2.2,
        4,
        3,
    ),
]


def _next_review(interval: int, repetitions: int) -> datetime:
    """Return a next_review_time that makes the card plausibly overdue."""
    if repetitions == 0:
        return datetime.now(timezone.utc)
    return datetime.now(timezone.utc) - timedelta(days=max(0, interval - 1))


def seed():
    database_url = os.environ.get("DATABASE_URL") or os.environ.get("DIRECT_DATABASE_URL")
    if not database_url:
        print("ERROR: DATABASE_URL environment variable is not set.")
        sys.exit(1)

    engine = create_engine(database_url, echo=False)
    Session = sessionmaker(bind=engine)

    created_user = False
    created_docs = 0
    created_cards = 0

    with Session() as session:
        # ------------------------------------------------------------------
        # User
        # ------------------------------------------------------------------
        user = session.query(User).filter_by(clerk_user_id=SEED_CLERK_USER_ID).first()
        if user:
            print(f"SKIP  user already exists (email={user.email}, id={user.user_id})")
        else:
            user = User(
                user_id=uuid.uuid4(),
                clerk_user_id=SEED_CLERK_USER_ID,
                email=SEED_EMAIL,
            )
            session.add(user)
            session.flush()  # obtain user_id before FK references
            created_user = True
            print(f"CREATE user email={SEED_EMAIL} id={user.user_id}")

        # ------------------------------------------------------------------
        # Documents
        # ------------------------------------------------------------------
        for title, file_type in SEED_DOCUMENTS:
            exists = session.query(Document).filter_by(user_id=user.user_id, title=title).first()
            if exists:
                print(f"SKIP  document already exists: {title!r}")
            else:
                doc = Document(
                    document_id=uuid.uuid4(),
                    user_id=user.user_id,
                    title=title,
                    file_type=file_type,
                    s3_uri=f"dev-bucket/{user.user_id}/{title.lower().replace(' ', '_')}.bin",
                    file_size=1024 * 50,
                    processing_status=ProcessingStatus.COMPLETED,
                    chunking_strategy=ChunkingStrategy.FIXED_SIZE,
                    total_chunks=10,
                    processed_at=datetime.now(timezone.utc),
                )
                session.add(doc)
                created_docs += 1
                print(f"CREATE document: {title!r}")

        # ------------------------------------------------------------------
        # Flashcards
        # ------------------------------------------------------------------
        for question, answer, ease, interval, reps in SEED_FLASHCARDS:
            exists = (
                session.query(Flashcard).filter_by(user_id=user.user_id, question=question).first()
            )
            if exists:
                print(f"SKIP  flashcard already exists: {question[:50]!r}")
            else:
                card = Flashcard(
                    user_id=user.user_id,
                    question=question,
                    answer=answer,
                    easiness_factor=ease,
                    interval=interval,
                    repetitions=reps,
                    next_review_time=_next_review(interval, reps),
                )
                session.add(card)
                created_cards += 1
                print(f"CREATE flashcard: {question[:50]!r}")

        session.commit()

    print()
    print("--- Seed summary ---")
    print(f"  Users created:     {'1' if created_user else '0 (already existed)'}")
    print(f"  Documents created: {created_docs}")
    print(f"  Flashcards created: {created_cards}")


if __name__ == "__main__":
    seed()
