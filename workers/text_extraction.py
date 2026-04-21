"""
Text extraction service for document processing.

This module provides text extraction from various file types including
PDF, images (via OCR), audio (via speech-to-text), plain text, and DOCX.
"""

import io
import logging

import pypdf
from docx import Document as DocxDocument

from api.config import settings
from models.document import FileType
from services.storage_client import get_storage_client

logger = logging.getLogger(__name__)


class TextExtractionError(Exception):
    """Exception raised when text extraction fails."""

    pass


class TextExtractor:
    """Service for extracting text from various file types."""

    def __init__(self):
        """Initialize the text extractor with the Supabase storage client."""
        self.storage_client = get_storage_client()

    def extract_text(self, storage_path: str, file_type: FileType) -> str:
        """
        Extract text from a document based on its file type.

        Args:
            storage_path: Supabase Storage path ({userId}/{documentId}/{filename})
                          or legacy s3:// URI (parsed for backward compat)
            file_type: Type of the file

        Returns:
            Extracted text as string

        Raises:
            TextExtractionError: If extraction fails or returns empty text
        """
        # Normalise path: strip legacy s3:// or supabase:// scheme if present
        path = storage_path
        if path.startswith("s3://") or path.startswith("supabase://"):
            # Strip scheme + bucket prefix, keep the {userId}/... portion
            path = path.split("/", 3)[-1]

        # Route to appropriate extraction method
        if file_type == FileType.PDF:
            extracted_text = self._extract_pdf(path)
        elif file_type == FileType.IMAGE:
            extracted_text = self._extract_image_ocr(path)
        elif file_type == FileType.AUDIO:
            extracted_text = self._extract_with_transcribe(path)
        elif file_type == FileType.TEXT:
            extracted_text = self._extract_text_file(path)
        elif file_type == FileType.DOCX:
            extracted_text = self._extract_docx(path)
        else:
            raise TextExtractionError(f"Unsupported file type: {file_type}")

        if not extracted_text or not extracted_text.strip():
            raise TextExtractionError("No text extracted from document")

        return extracted_text.strip()

    def _extract_pdf(self, path: str) -> str:
        """
        Extract text from a PDF using pypdf.

        Works for PDFs that have a text layer (the vast majority of modern PDFs —
        lecture slides, research papers, textbooks). Scanned-only PDFs will return
        empty text and raise TextExtractionError.

        Args:
            path: Supabase Storage path

        Returns:
            Extracted text (pages joined with double newlines)
        """
        try:
            file_bytes = self.storage_client.download(path)
            if not file_bytes:
                raise TextExtractionError("Downloaded PDF is empty")

            reader = pypdf.PdfReader(io.BytesIO(file_bytes))
            pages = []
            for page in reader.pages:
                text = page.extract_text()
                if text and text.strip():
                    pages.append(text.strip())

            return "\n\n".join(pages)
        except TextExtractionError:
            raise
        except Exception as e:
            raise TextExtractionError(f"PDF extraction failed: {e}") from e

    def _extract_image_ocr(self, path: str) -> str:
        """
        Extract text from an image using RapidOCR (pure pip, no system deps).

        Args:
            path: Supabase Storage path

        Returns:
            OCR-extracted text
        """
        try:
            import numpy as np
            from PIL import Image
            from rapidocr_onnxruntime import RapidOCR

            file_bytes = self.storage_client.download(path)
            if not file_bytes:
                raise TextExtractionError("Downloaded image is empty")
            image = Image.open(io.BytesIO(file_bytes)).convert("RGB")
            img_array = np.array(image)
            engine = RapidOCR()
            result, _ = engine(img_array)
            if not result:
                return ""
            return "\n".join([item[1] for item in result])
        except TextExtractionError:
            raise
        except Exception as e:
            raise TextExtractionError(f"Image OCR failed: {e}") from e

    def _extract_with_transcribe(self, path: str, timeout: int = 300) -> str:
        """
        Transcribe audio using Cloudflare Workers AI (@cf/openai/whisper).

        Sends raw audio bytes as application/octet-stream to the Whisper
        endpoint. Synchronous httpx call — safe here because this method
        runs in a background thread (BackgroundTasks), not the async loop.

        Args:
            path: Supabase Storage path
            timeout: Request timeout in seconds (default 300)

        Returns:
            Transcribed text
        """
        try:
            import httpx

            file_bytes = self.storage_client.download(path)
            if not file_bytes:
                raise TextExtractionError("Downloaded audio file is empty")

            if not settings.cloudflare_account_id or not settings.cloudflare_api_token:
                raise TextExtractionError(
                    "Cloudflare credentials not configured. "
                    "Set CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN."
                )

            endpoint = (
                f"https://api.cloudflare.com/client/v4/accounts/"
                f"{settings.cloudflare_account_id}/ai/run/@cf/openai/whisper"
            )
            headers = {
                "Authorization": f"Bearer {settings.cloudflare_api_token}",
                "Content-Type": "application/octet-stream",
            }
            response = httpx.post(endpoint, content=file_bytes, headers=headers, timeout=timeout)
            response.raise_for_status()
            result = response.json()
            text = result.get("result", {}).get("text", "")
            if not text:
                raise TextExtractionError("Cloudflare Whisper returned empty transcript")
            return text.strip()
        except TextExtractionError:
            raise
        except Exception as e:
            raise TextExtractionError(f"Audio transcription failed: {e}") from e

    def _extract_text_file(self, path: str) -> str:
        """
        Extract text from a plain text file stored in Supabase Storage.

        Args:
            path: Supabase Storage path

        Returns:
            File content as text
        """
        try:
            content = self.storage_client.download(path)
            try:
                return content.decode("utf-8")
            except UnicodeDecodeError:
                return content.decode("latin-1")
        except Exception as e:
            raise TextExtractionError(f"Text file extraction failed: {e}") from e

    def _extract_docx(self, path: str) -> str:
        """
        Extract text from a DOCX file stored in Supabase Storage.

        Extracts both paragraph text and table cell content so that structured
        data (e.g. lecture summary tables, comparison grids) is not silently
        dropped.  Table rows are joined with " | " to preserve column context,
        and each row is kept as a separate line so the chunker sees natural
        boundaries.

        Args:
            path: Supabase Storage path

        Returns:
            Extracted text from document (paragraphs + table content)
        """
        try:
            file_bytes = self.storage_client.download(path)
            doc = DocxDocument(io.BytesIO(file_bytes))

            parts: list[str] = []

            # Iterate document body in order so paragraphs and tables are
            # interleaved correctly rather than all tables appended at the end.
            for block in doc.element.body:
                tag = block.tag.split("}")[-1] if "}" in block.tag else block.tag

                if tag == "p":
                    # Paragraph
                    from docx.oxml.ns import qn

                    # Reconstruct text from runs to handle formatting spans
                    text = (
                        "".join(
                            run.text
                            for run in block.iterchildren(qn("w:r"))
                            if hasattr(run, "text") and run.text
                        )
                        or block.text_content
                        if hasattr(block, "text_content")
                        else ""
                    )
                    # Fall back: use the high-level Paragraph API
                    if not text.strip():
                        continue
                    parts.append(text.strip())

                elif tag == "tbl":
                    # Table — each row becomes one line with " | " separators
                    from docx.oxml.ns import qn as _qn

                    for row in block.iterchildren(_qn("w:tr")):
                        cell_texts = []
                        for cell in row.iterchildren(_qn("w:tc")):
                            cell_text = " ".join(
                                "".join(p.itertext()).strip()
                                for p in cell.iterchildren(_qn("w:p"))
                                if "".join(p.itertext()).strip()
                            )
                            if cell_text:
                                cell_texts.append(cell_text)
                        if cell_texts:
                            parts.append(" | ".join(cell_texts))

            if not parts:
                # Fallback: use the simpler python-docx paragraph API
                parts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]

            return "\n\n".join(parts)
        except Exception as e:
            raise TextExtractionError(f"DOCX extraction failed: {e}") from e
