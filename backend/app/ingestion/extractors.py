"""Format-specific text extraction (Phase 6.2).

No chunking, no embedding. Pure text in, string out.
"""
from pathlib import Path


MAX_EXTRACTED_CHARS = 5 * 1024 * 1024  # 5 MB of text


class ExtractionError(Exception):
    """Raised when text extraction fails. Message is client-safe."""


def extract_for_content_type(path: Path, content_type: str) -> str:
    """Dispatch to the correct extractor. Raises ExtractionError."""
    if content_type == "application/pdf":
        return _extract_pdf(path)
    if content_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
        return _extract_docx(path)
    if content_type == "text/plain":
        return _extract_txt(path)
    if content_type in ("text/markdown", "text/x-markdown", "application/x-markdown"):
        return _extract_txt(path)
    raise ExtractionError("Unsupported content type")


def _extract_pdf(path: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError:
        raise ExtractionError("PDF extraction unavailable") from None
    try:
        reader = PdfReader(str(path))
    except Exception:
        raise ExtractionError("Cannot open PDF") from None

    try:
        if reader.is_encrypted:
            raise ExtractionError("PDF is encrypted")
    except ExtractionError:
        raise
    except Exception:
        pass  # is_encrypted may raise; fall through to attempt extraction

    parts: list[str] = []
    total = 0
    for page in reader.pages:
        try:
            text = page.extract_text() or ""
        except Exception:
            raise ExtractionError("Failed to extract a PDF page") from None
        if text:
            parts.append(text)
            total += len(text)
            if total > MAX_EXTRACTED_CHARS:
                raise ExtractionError("Extracted text exceeds limit")
    if not parts:
        raise ExtractionError("No extractable text in PDF")
    return "\n".join(parts)


def _extract_docx(path: Path) -> str:
    try:
        from docx import Document as _DocxDoc
    except ImportError:
        raise ExtractionError("DOCX extraction unavailable") from None
    try:
        doc = _DocxDoc(str(path))
    except Exception:
        raise ExtractionError("Cannot open DOCX") from None

    parts: list[str] = []
    total = 0
    for para in doc.paragraphs:
        if para.text:
            parts.append(para.text)
            total += len(para.text)
            if total > MAX_EXTRACTED_CHARS:
                raise ExtractionError("Extracted text exceeds limit")
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                if cell.text:
                    parts.append(cell.text)
                    total += len(cell.text)
                    if total > MAX_EXTRACTED_CHARS:
                        raise ExtractionError("Extracted text exceeds limit")

    if not parts:
        raise ExtractionError("No extractable text in DOCX")
    return "\n".join(parts)


def _extract_txt(path: Path) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="strict") as f:
            text = f.read(MAX_EXTRACTED_CHARS + 1)
    except UnicodeDecodeError:
        raise ExtractionError("File is not valid UTF-8") from None
    except Exception:
        raise ExtractionError("Cannot read file") from None

    if len(text) > MAX_EXTRACTED_CHARS:
        raise ExtractionError("Extracted text exceeds limit")
    if not text.strip():
        raise ExtractionError("No extractable text")
    return text
