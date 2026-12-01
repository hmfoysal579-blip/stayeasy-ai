"""Ingestion orchestration service (Phase 6.2).

Called by the /api/documents/{id}/ingest endpoint. Handles:
- Lookup or creation of the extraction row.
- Physical file resolution via Phase 6.1's storage service.
- Extraction dispatch via extractors.py.
- Persisting success or failure atomically.

Idempotent: re-running on the same document UPDATES the existing row
(no duplicate extraction rows — enforced by unique(document_id)).
"""
import logging
from datetime import datetime
from sqlalchemy.orm import Session

from backend.app.database.models.document import Document
from backend.app.database.models.document_extraction import DocumentExtraction
from backend.app.ingestion.extractors import (
    ExtractionError,
    extract_for_content_type,
)
from backend.app.storage.documents import resolve_document_path


logger = logging.getLogger(__name__)


def ingest_document(db: Session, document: Document) -> DocumentExtraction:
    """Extract and persist text for one document.

    Caller is responsible for authorization and hotel isolation.
    Returns the persisted DocumentExtraction row.
    """
    # Find or create the extraction row
    extraction = (
        db.query(DocumentExtraction)
        .filter(DocumentExtraction.document_id == document.id)
        .first()
    )
    if extraction is None:
        extraction = DocumentExtraction(
            document_id=document.id,
            extraction_status="pending",
        )
        db.add(extraction)
        db.commit()
        db.refresh(extraction)

    # Resolve physical file
    try:
        path = resolve_document_path(document.hotel_id, document.stored_filename)
    except (FileNotFoundError, ValueError):
        return _record_failure(
            db, extraction, "Document file not found on disk"
        )

    # Extract
    try:
        text = extract_for_content_type(path, document.content_type)
    except ExtractionError as exc:
        return _record_failure(db, extraction, str(exc)[:500])
    except Exception:
        logger.warning(
            "Unexpected extraction exception for document id=%s",
            document.id,
        )
        return _record_failure(db, extraction, "Unexpected extraction error")

    # Success
    extraction.extracted_text = text
    extraction.char_count = len(text)
    extraction.word_count = len(text.split())
    extraction.extraction_status = "success"
    extraction.extraction_error = None
    extraction.extracted_at = datetime.utcnow()
    db.commit()
    db.refresh(extraction)
    return extraction


def _record_failure(
    db: Session,
    extraction: DocumentExtraction,
    safe_message: str,
) -> DocumentExtraction:
    extraction.extraction_status = "failed"
    extraction.extraction_error = safe_message
    extraction.extracted_text = None
    extraction.char_count = None
    extraction.word_count = None
    extraction.extracted_at = None
    db.commit()
    db.refresh(extraction)
    return extraction
