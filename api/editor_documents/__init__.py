"""Editor documents API package."""

from fastapi import APIRouter

from api.editor_documents.coach import router as _coach_router
from api.editor_documents.crud import router as _crud_router
from api.editor_documents.sharing import router as _sharing_router

router = APIRouter(prefix="/editor-docs", tags=["editor-docs"])
router.include_router(_crud_router)
router.include_router(_sharing_router)
router.include_router(_coach_router)

__all__ = ["router"]
