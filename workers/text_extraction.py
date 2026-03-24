"""
Text extraction service for document processing.

This module provides text extraction from various file types including
PDF, images (via OCR), audio (via speech-to-text), plain text, and DOCX.
"""

import io
from docx import Document as DocxDocument
import pypdf
from models.document import FileType
from services.storage_client import get_storage_client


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
            raise TextExtractionError(
                "Image OCR is not yet implemented. Please upload PDF or text files."
            )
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

    def _extract_with_transcribe(self, path: str, timeout: int = 300) -> str:
        """
        Extract text from audio file.

        Downloads from Supabase Storage. AWS Transcribe is replaced in this
        migration; integrate Whisper or another STT service as needed.

        Args:
            path: Supabase Storage path
            timeout: Unused placeholder for API compatibility

        Returns:
            Transcribed text
        """
        try:
            file_bytes = self.storage_client.download(path)
            if not file_bytes:
                raise TextExtractionError("Downloaded audio file is empty")
            # TODO: integrate Whisper or another STT service
            raise TextExtractionError(
                "Speech-to-text extraction not yet implemented for new stack. "
                "Integrate OpenAI Whisper or Cloudflare Workers AI."
            )
        except TextExtractionError:
            raise
        except Exception as e:
            raise TextExtractionError(f"Audio extraction failed: {e}") from e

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
