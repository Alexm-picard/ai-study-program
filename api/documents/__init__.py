"""Documents API package."""

from fastapi import APIRouter

from api.documents.crud import router as _crud_router
from api.documents.upload import (  # noqa: F401
    _choose_chunking_strategy,
    _process_document_background,
    get_file_size_limit,
    validate_file_type,
)
from api.documents.upload import (
    router as _upload_router,
)

router = APIRouter(prefix="/documents", tags=["documents"])
router.include_router(_upload_router)
router.include_router(_crud_router)

__all__ = [
    "router",
    "validate_file_type",
    "get_file_size_limit",
    "_choose_chunking_strategy",
    "_process_document_background",
]
