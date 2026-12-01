"""Document storage service (Phase 6.1).

Responsibilities:
- Resolve storage base against the actual project root (D12).
- Enforce realpath containment (D8, D15).
- Stream uploads in bounded chunks with actual-byte size cap (D14).
- Inspect file content for real PDF/DOCX/TXT/MD (Correction 3).
- Clean up partial files on any failure.

No ingestion, no extraction, no chunking, no embeddings — those are
Step 6.2+.
"""
from __future__ import annotations

import logging
import uuid
import zipfile
from pathlib import Path
from typing import Set, Tuple

from fastapi import UploadFile

from backend.app.config.settings import settings


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Constants (D14)
# ---------------------------------------------------------------------------

MAX_DOCUMENT_SIZE_MB = 10
MAX_DOCUMENT_SIZE_BYTES = MAX_DOCUMENT_SIZE_MB * 1024 * 1024
CHUNK_SIZE = 64 * 1024

ALLOWED_CONTENT_TYPES: Set[str] = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "text/plain",
    "text/markdown",
    "text/x-markdown",
    "application/x-markdown",
}

ALLOWED_EXTENSIONS: Set[str] = {".pdf", ".docx", ".txt", ".md"}

CONTENT_TYPE_BY_EXTENSION = {
    ".pdf": {"application/pdf"},
    ".docx": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document"},
    ".txt": {"text/plain"},
    ".md": {"text/markdown", "text/x-markdown", "application/x-markdown"},
}

# ZIP resource limits (avoid unbounded recursion / decompression bombs).
MAX_ZIP_ENTRIES = 1000
MAX_ZIP_ENTRY_UNCOMPRESSED = 50 * 1024 * 1024  # 50 MB per entry


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

class OversizedDocumentError(Exception):
    """Raised when actual bytes exceed MAX_DOCUMENT_SIZE_BYTES."""


class ContentValidationError(Exception):
    """Raised when file content does not match its declared type (D16)."""


# ---------------------------------------------------------------------------
# Project root + storage base (D12)
# ---------------------------------------------------------------------------

_HERE = Path(__file__).resolve()
# {root}/backend/app/storage/documents.py → 4 parents up = {root}
_PROJECT_ROOT = _HERE.parent.parent.parent.parent

# Fail loudly if the layout is not as expected.
if not (_PROJECT_ROOT / "backend" / "app" / "main.py").is_file():
    raise RuntimeError(
        f"Cannot resolve project root from {_HERE} "
        f"(expected {_PROJECT_ROOT}/backend/app/main.py)"
    )


def get_storage_base() -> Path:
    """Resolve settings.documents_storage_dir against project root (D12)."""
    cfg = settings.documents_storage_dir
    base = Path(cfg)
    if base.is_absolute():
        return base.resolve()
    return (_PROJECT_ROOT / base).resolve()


def _assert_contained(target: Path, base: Path) -> None:
    """Raise ValueError if target escapes base after resolution (D8, D15)."""
    resolved = target.resolve()
    if not resolved.is_relative_to(base):
        raise ValueError("Path escapes storage base")


def generate_stored_filename(original_filename: str) -> str:
    """Return a server-generated, UUID-based filename. Extension preserved."""
    ext = Path(original_filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ContentValidationError("Unsupported extension")
    return f"{uuid.uuid4().hex}{ext}"


# ---------------------------------------------------------------------------
# Content inspection (Correction 3)
# ---------------------------------------------------------------------------

def inspect_document_content(path: Path, content_type: str) -> None:
    """Validate the file at `path` against its declared content_type.

    Raises ContentValidationError on mismatch. Never raises on I/O errors —
    those bubble up as OSError and are handled by the caller.
    """
    if content_type == "application/pdf":
        _validate_pdf(path)
    elif content_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
        _validate_docx(path)
    elif content_type in ("text/plain", "text/markdown", "text/x-markdown", "application/x-markdown"):
        _validate_text(path)
    else:
        raise ContentValidationError("Unsupported content type")


def _validate_pdf(path: Path) -> None:
    with open(path, "rb") as f:
        header = f.read(8)
    if not header.startswith(b"%PDF-"):
        raise ContentValidationError("Not a valid PDF")


def _validate_docx(path: Path) -> None:
    if not zipfile.is_zipfile(path):
        raise ContentValidationError("Not a valid ZIP archive")
    try:
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
            if len(names) > MAX_ZIP_ENTRIES:
                raise ContentValidationError("ZIP archive has too many entries")
            for name in names:
                info = zf.getinfo(name)
                if info.file_size > MAX_ZIP_ENTRY_UNCOMPRESSED:
                    raise ContentValidationError("ZIP entry too large")
            if "[Content_Types].xml" not in names:
                raise ContentValidationError("DOCX missing [Content_Types].xml")
            if "word/document.xml" not in names:
                raise ContentValidationError("DOCX missing word/document.xml")
    except zipfile.BadZipFile:
        raise ContentValidationError("Not a valid ZIP archive") from None


def _validate_text(path: Path) -> None:
    with open(path, "rb") as f:
        data = f.read()
    if b"\x00" in data:
        raise ContentValidationError("Text file contains NUL bytes")
    try:
        data.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        raise ContentValidationError("Text file is not valid UTF-8") from None


# ---------------------------------------------------------------------------
# Save (D14 byte-cap, D8 containment, cleanup)
# ---------------------------------------------------------------------------

async def save_document(
    hotel_id: int,
    original_filename: str,
    upload: UploadFile,
    content_type: str,
) -> Tuple[str, int]:
    """Write the upload to disk with size + content enforcement.

    Returns (stored_filename, actual_size_bytes).
    Raises: OversizedDocumentError, ContentValidationError, ValueError, OSError.
    """
    stored_filename = generate_stored_filename(original_filename)
    base = get_storage_base()
    target = base / str(hotel_id) / stored_filename

    # Containment check #1 — before mkdir
    _assert_contained(target, base)
    target.parent.mkdir(parents=True, exist_ok=True)
    # Containment check #2 — after mkdir (symlinks could have been created)
    _assert_contained(target, base)

    total = 0
    try:
        # Containment check #3 — right before opening the file
        _assert_contained(target, base)
        with open(target, "wb") as f:
            while True:
                chunk = await upload.read(CHUNK_SIZE)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_DOCUMENT_SIZE_BYTES:
                    raise OversizedDocumentError()
                f.write(chunk)
        # Content inspection happens AFTER write (needs a real file for DOCX)
        inspect_document_content(target, content_type)
    except Exception:
        # Clean up the partial file on ANY failure (D14, clarification B)
        try:
            if target.exists():
                target.unlink()
        except OSError:
            logger.warning("Could not clean up partial file")
        raise

    return stored_filename, total


# ---------------------------------------------------------------------------
# Resolve for downloads
# ---------------------------------------------------------------------------

def resolve_document_path(hotel_id: int, stored_filename: str) -> Path:
    """Return absolute path for a stored file, verifying containment.

    Raises ValueError on escape, FileNotFoundError if missing.
    """
    base = get_storage_base()
    target = base / str(hotel_id) / stored_filename
    _assert_contained(target, base)
    if not target.is_file():
        raise FileNotFoundError("Document file not found")
    return target


# ---------------------------------------------------------------------------
# Internal cleanup (failure paths only)
# ---------------------------------------------------------------------------

def delete_document_file(hotel_id: int, stored_filename: str) -> None:
    """Remove a file. Idempotent. Used only for cleanup after DB commit failure."""
    try:
        base = get_storage_base()
        target = base / str(hotel_id) / stored_filename
        if target.is_file():
            target.unlink()
    except OSError:
        logger.warning("delete_document_file: could not remove file")
