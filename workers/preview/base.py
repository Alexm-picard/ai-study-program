"""Base types for preview generation results."""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class PreviewResult:
    """Result of a preview generation operation.

    Attributes:
        preview_type: One of "image", "html", "text", "audio".
        content: URL string, HTML string, list of text lines, or dict.
        metadata: Optional additional metadata about the preview.
    """

    preview_type: str  # "image" | "html" | "text" | "audio"
    content: Any  # URL string, HTML string, list of lines, or dict
    metadata: dict | None = field(default=None)
