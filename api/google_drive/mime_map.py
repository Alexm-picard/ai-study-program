"""MIME type mappings for Google Drive integration."""

# Maps Google Workspace MIME types to (export_mime_type, new_extension).
# Files with these types must be exported (not downloaded directly).
_GOOGLE_EXPORT_MAP: dict[str, tuple[str, str]] = {
    "application/vnd.google-apps.document": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "docx",
    ),
    "application/vnd.google-apps.presentation": ("application/pdf", "pdf"),
    "application/vnd.google-apps.spreadsheet": ("text/plain", "txt"),
}
