"""Repository package — one module per aggregate.

Importing ``services.repositories.ChatRepository`` etc. pulls a thin DB
access layer that services can depend on without reaching into the ORM
directly. Adding a new repository here means (1) a file under this
package, (2) the re-export below, and (3) a smoke test mirroring the
existing patterns in ``tests/``.
"""

from services.repositories.chat_repository import ChatRepository
from services.repositories.chunk_repository import ChunkRepository
from services.repositories.document_repository import DocumentRepository
from services.repositories.flashcard_repository import FlashcardRepository
from services.repositories.user_repository import UserRepository

__all__ = [
    "ChatRepository",
    "ChunkRepository",
    "DocumentRepository",
    "FlashcardRepository",
    "UserRepository",
]
