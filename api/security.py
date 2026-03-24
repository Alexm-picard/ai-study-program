"""Security utilities for input validation and sanitization."""

import bleach
from typing import Optional


# Allowed HTML tags for sanitization (very restrictive for security)
ALLOWED_TAGS = []  # No HTML tags allowed
ALLOWED_ATTRIBUTES = {}  # No attributes allowed


def sanitize_input(text: str, max_length: Optional[int] = None) -> str:
    """
    Sanitize user input to prevent XSS attacks.

    This function:
    - Removes all HTML tags
    - Escapes special characters
    - Optionally truncates to max_length

    Args:
        text: Input text to sanitize
        max_length: Optional maximum length to truncate to

    Returns:
        Sanitized text safe for storage and display

    Requirements: 12.9
    """
    if not text:
        return text

    # Remove all HTML tags and escape special characters
    sanitized = bleach.clean(
        text,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        strip=True,  # Strip disallowed tags instead of escaping
    )

    # Truncate if max_length specified
    if max_length and len(sanitized) > max_length:
        sanitized = sanitized[:max_length]

    return sanitized


def validate_file_content(content: bytes, file_type: str) -> bool:
    """
    Validate file content for security.

    Performs basic validation to ensure file content matches expected type.

    Args:
        content: File content bytes
        file_type: Expected file type

    Returns:
        True if content appears valid, False otherwise

    Requirements: 12.8, 14.4
    """
    if not content:
        return False

    # Check file size is reasonable (not empty, not suspiciously small)
    if len(content) < 10:
        return False

    # Basic magic number validation for common file types
    magic_numbers = {
        "PDF": b"%PDF",
        "IMAGE": [b"\xff\xd8\xff", b"\x89PNG"],  # JPEG, PNG
        "AUDIO": [b"ID3", b"RIFF"],  # MP3, WAV
    }

    if file_type in magic_numbers:
        expected = magic_numbers[file_type]
        if isinstance(expected, list):
            # Check if content starts with any of the expected magic numbers
            if not any(content.startswith(magic) for magic in expected):
                return False
        else:
            # Check if content starts with the expected magic number
            if not content.startswith(expected):
                return False

    return True


def sanitize_filename(filename: str) -> str:
    """
    Sanitize filename to prevent path traversal attacks.

    Args:
        filename: Original filename

    Returns:
        Sanitized filename safe for storage
    """
    if not filename:
        return "unnamed"

    # Remove path separators and special characters
    sanitized = filename.replace("/", "_").replace("\\", "_")
    sanitized = sanitized.replace("..", "_")

    # Remove any null bytes
    sanitized = sanitized.replace("\x00", "")

    # Limit length
    if len(sanitized) > 255:
        # Keep extension if present
        parts = sanitized.rsplit(".", 1)
        if len(parts) == 2:
            name, ext = parts
            sanitized = name[:250] + "." + ext
        else:
            sanitized = sanitized[:255]

    return sanitized or "unnamed"
