"""Study session API package.

Aggregates query, flashcards, chat, and analytics sub-routers into a single
``router`` exposed at ``/study``.

``get_rag_engine`` and ``get_flashcard_service`` are re-exported on this
package so tests can patch them via ``patch("api.study.get_rag_engine")``.
Sub-modules look these symbols up through the package namespace at request
time, so monkey-patching the attribute on this module rebinds the reference
the handlers use.
"""

from fastapi import APIRouter

from api.study.analytics import router as _analytics_router
from api.study.chat import router as _chat_router
from api.study.flashcards import router as _flashcards_router
from api.study.query import router as _query_router

# Re-export service factories so tests can patch ``api.study.<name>`` and
# sub-modules can look them up on the package at request time.
from services.flashcard_service import get_flashcard_service  # noqa: F401
from services.rag import get_rag_engine  # noqa: F401

router = APIRouter(prefix="/study", tags=["study"])
router.include_router(_query_router)
router.include_router(_flashcards_router)
router.include_router(_chat_router)
router.include_router(_analytics_router)


__all__ = ["router", "get_rag_engine", "get_flashcard_service"]
