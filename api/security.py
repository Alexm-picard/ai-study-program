"""Security utilities for input validation and sanitization.

Two distinct concerns live here:

1. ``sanitize_display_text`` / ``sanitize_input`` — strips HTML for text that
   is stored in the DB *and rendered in the UI* (flashcard Q/A, document
   titles, usernames). Prevents stored-XSS.

2. ``validate_prompt`` — used exclusively on text that feeds an LLM. Does
   *not* strip characters (bleach mangles legitimate chemistry/code queries
   such as ``<protein>`` or ``O(n²)``). Instead it enforces length limits,
   trims whitespace, rejects empty strings, and logs every prompt so abuse
   can be reviewed. Prompt-injection mitigation lives in the system-prompt
   template (``services/rag/prompts.py``), not here.
"""

import logging
import re

import bleach

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Display-context sanitization (prevents stored XSS in UI-rendered text)
# ---------------------------------------------------------------------------

_ALLOWED_TAGS: list = []
_ALLOWED_ATTRIBUTES: dict = {}


def sanitize_display_text(text: str, max_length: int | None = None) -> str:
    """Strip HTML tags and truncate text that will be rendered in the UI.

    Use this for: document titles, flashcard questions/answers, usernames.
    Do NOT use this for LLM prompt text — use ``validate_prompt`` instead.
    """
    if not text:
        return text

    sanitized = bleach.clean(
        text,
        tags=_ALLOWED_TAGS,
        attributes=_ALLOWED_ATTRIBUTES,
        strip=True,
    )

    if max_length and len(sanitized) > max_length:
        sanitized = sanitized[:max_length]

    return sanitized


# Backwards-compatible alias used by non-LLM call sites (document titles, etc.)
def sanitize_input(text: str, max_length: int | None = None) -> str:
    """Alias for ``sanitize_display_text``. Prefer the explicit name in new code."""
    return sanitize_display_text(text, max_length)


# ---------------------------------------------------------------------------
# LLM prompt validation (does NOT alter content)
# ---------------------------------------------------------------------------

# Characters that look like prompt-injection attempts — not stripped (that
# would break legitimate content) but logged so ops can review patterns.
_INJECTION_PATTERNS = re.compile(
    r"(ignore (previous|above|all) instructions?|"
    r"you are now|act as|disregard your|forget your|"
    r"system prompt|<\|im_start\||<\|im_end\||"
    r"\[INST\]|\[/INST\]|<<SYS>>|<</SYS>>)",
    re.IGNORECASE,
)


def validate_prompt(text: str, max_length: int = 1000) -> str:
    """Validate and return text destined for an LLM prompt.

    Guarantees:
    - Non-empty after stripping leading/trailing whitespace.
    - At most ``max_length`` characters (hard truncation).
    - Suspicious injection patterns are logged (not blocked — the system
      prompt instructs the model to refuse out-of-scope commands).

    Raises ``ValueError`` if the result would be empty.
    """
    if not text:
        raise ValueError("Prompt must not be empty")

    cleaned = text.strip()

    if not cleaned:
        raise ValueError("Prompt must not be empty after stripping whitespace")

    if len(cleaned) > max_length:
        logger.warning("Prompt truncated from %d to %d characters", len(cleaned), max_length)
        cleaned = cleaned[:max_length]

    if _INJECTION_PATTERNS.search(cleaned):
        logger.warning(
            "Potential prompt-injection pattern detected in user input (first 120 chars): %s",
            cleaned[:120],
        )

    return cleaned


# ---------------------------------------------------------------------------
# File validation
# ---------------------------------------------------------------------------


def validate_file_content(content: bytes, file_type: str) -> bool:
    """Basic magic-number validation that file content matches its declared type.

    Returns True only when the first bytes of ``content`` match a signature
    expected for ``file_type``. DOCX is treated as a ZIP container. TEXT has
    no signature, so it is accepted when it decodes as UTF-8/latin-1.
    """
    if not content or len(content) < 10:
        return False

    magic_numbers: dict = {
        "PDF": [b"%PDF"],
        "IMAGE": [b"\xff\xd8\xff", b"\x89PNG"],
        "AUDIO": [b"ID3", b"RIFF", b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"],
        # DOCX is a ZIP archive. Accept the three ZIP variants: regular,
        # empty archive, and spanned. Empty/spanned shouldn't occur in a
        # real DOCX, but matching the canonical ZIP signatures avoids
        # missing legitimate uploads produced by quirky office suites.
        "DOCX": [b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"],
    }

    if file_type == "TEXT":
        # Text files have no magic number. Reject binaries by requiring
        # the prefix to decode as UTF-8 (with a small BOM tolerance).
        sample = content[:4096]
        if sample.startswith(b"\xef\xbb\xbf"):
            sample = sample[3:]
        try:
            sample.decode("utf-8")
            return True
        except UnicodeDecodeError:
            return False

    if file_type in magic_numbers:
        expected = magic_numbers[file_type]
        if not any(content.startswith(magic) for magic in expected):
            return False

    return True


# ---------------------------------------------------------------------------
# Content-hazard scanning (macro + JS detection for office formats)
# ---------------------------------------------------------------------------

# PDF structural tokens that indicate active content. Individually these are
# not proof of malicious intent (a benign PDF may embed a form or link), but
# on a study platform they are high-signal and low-utility: we reject rather
# than sandbox. Applied to the first 2 MB only — larger PDFs fall through
# and are accepted; the rationale is that the hazardous tokens live in the
# trailer/catalog which is near the start for most authoring tools.
_PDF_HAZARD_MARKERS = (
    b"/JavaScript",
    b"/JS",
    b"/Launch",
    b"/OpenAction",
    b"/AA",  # Additional Actions
    b"/EmbeddedFile",
)

# DOCX archive members that indicate macros or ActiveX controls. python-docx
# ignores macros so there's no text-extraction upside — reject the upload.
_DOCX_HAZARD_MEMBERS = (
    "word/vbaProject.bin",  # VBA macros
    "word/vbaData.xml",
)


def scan_file_content(content: bytes, file_type: str) -> tuple[bool, str]:
    """Return ``(ok, reason)`` for uploaded file content.

    Complements :func:`validate_file_content` (which only checks magic
    bytes) by looking for active content that is out-of-scope for a
    note-study platform: JavaScript inside PDFs, VBA macros or ActiveX
    inside DOCX, executable members in DOCX ZIP archives.

    When ``ok=False`` the reason is a short human-readable string safe to
    surface to the user. Callers should raise HTTP 400 with that string.
    """
    if not content:
        return False, "empty file"

    file_type = file_type.upper()

    if file_type == "PDF":
        sample = content[:2_000_000]
        for marker in _PDF_HAZARD_MARKERS:
            if marker in sample:
                return False, (
                    f"PDF contains disallowed active content "
                    f"({marker.decode('ascii', errors='replace')})"
                )
        return True, "ok"

    if file_type == "DOCX":
        import zipfile
        from io import BytesIO

        try:
            with zipfile.ZipFile(BytesIO(content)) as zf:
                names = set(zf.namelist())
        except zipfile.BadZipFile:
            return False, "DOCX is not a valid ZIP archive"

        for hazard in _DOCX_HAZARD_MEMBERS:
            if hazard in names:
                return False, f"DOCX contains macros ({hazard})"

        # Any executable extension inside the archive is suspicious — there
        # are no legitimate office documents that embed these.
        blocked_exts = (".exe", ".bat", ".cmd", ".com", ".scr", ".vbs", ".js", ".jse", ".ps1")
        for name in names:
            lowered = name.lower()
            if lowered.endswith(blocked_exts):
                return False, f"DOCX embeds a disallowed file type: {name}"

        # ActiveX membership is a strong signal — XLSX uses similar folders
        # but our pipeline only accepts DOCX so reject on sight.
        if any(n.startswith("word/activeX/") for n in names):
            return False, "DOCX contains ActiveX controls"

        return True, "ok"

    # Other file types have no additional scan defined — return ok so the
    # caller treats them like before.
    return True, "ok"


# ---------------------------------------------------------------------------
# Filename sanitization (path-traversal prevention)
# ---------------------------------------------------------------------------


def sanitize_filename(filename: str) -> str:
    """Remove path-traversal characters and enforce length limits."""
    if not filename:
        return "unnamed"

    sanitized = filename.replace("/", "_").replace("\\", "_")
    sanitized = sanitized.replace("..", "_")
    sanitized = sanitized.replace("\x00", "")

    if len(sanitized) > 255:
        parts = sanitized.rsplit(".", 1)
        if len(parts) == 2:
            name, ext = parts
            sanitized = name[:250] + "." + ext
        else:
            sanitized = sanitized[:255]

    return sanitized or "unnamed"
