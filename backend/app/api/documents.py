"""Document API endpoints (Phase 6.1)."""
import logging
from typing import List
from pathlib import Path

from fastapi import (
    APIRouter, Depends, HTTPException, UploadFile, File, Query,
)
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.database.models.document import Document
from backend.app.database.models.user import User
from backend.app.database.schemas.document import (
    DocumentResponse,
    DocumentListItemResponse,
    DocumentListResponse,
)
from backend.app.security.dependencies import get_current_user
from backend.app.config.settings import settings
from backend.app.database.models.document_extraction import DocumentExtraction
from backend.app.database.schemas.document_extraction import ExtractionResponse
from backend.app.ingestion.service import ingest_document
from backend.app.database.schemas.document_embedding import EmbedResponse
from backend.app.embeddings.service import embed_document, EmbeddingServiceError
from backend.app.storage.documents import (
    ALLOWED_CONTENT_TYPES,
    ALLOWED_EXTENSIONS,
    CONTENT_TYPE_BY_EXTENSION,
    ContentValidationError,
    OversizedDocumentError,
    delete_document_file,
    resolve_document_path,
    save_document,
)


logger = logging.getLogger(__name__)

router = APIRouter(tags=["documents"])

ALLOWED_ROLES = ("admin", "manager", "reception")

# Suspicious filename heuristic (D2 — best-effort, not content scanning)
_SUSPICIOUS_FILENAME_KEYWORDS = (
    "passport", "ssn", "social-security", "social_security",
    "credit-card", "credit_card", "creditcard",
    "password", "secret", "api-key", "apikey",
)


async def require_document_access(
    current_user: User = Depends(get_current_user),
) -> User:
    """Shared authorization for all document endpoints (D1, D2, D9)."""
    if current_user.hotel_id is None:
        raise HTTPException(
            status_code=403,
            detail="Documents require a hotel scope",
        )
    if current_user.role not in ALLOWED_ROLES:
        raise HTTPException(
            status_code=403,
            detail="Insufficient role for document operations",
        )
    return current_user


INGEST_ALLOWED_ROLES = ("admin", "manager")

EMBED_ALLOWED_ROLES = ("admin", "manager")


async def require_embed_access(
    current_user: User = Depends(get_current_user),
) -> User:
    """Embedding authorization: hotel scope + admin/manager."""
    if current_user.hotel_id is None:
        raise HTTPException(
            status_code=403, detail="Embedding requires a hotel scope"
        )
    if current_user.role not in EMBED_ALLOWED_ROLES:
        raise HTTPException(
            status_code=403, detail="Insufficient role for embedding"
        )
    return current_user


async def require_ingest_access(
    current_user: User = Depends(get_current_user),
) -> User:
    """Ingestion authorization: hotel scope + admin/manager role only."""
    if current_user.hotel_id is None:
        raise HTTPException(
            status_code=403,
            detail="Ingestion requires a hotel scope",
        )
    if current_user.role not in INGEST_ALLOWED_ROLES:
        raise HTTPException(
            status_code=403,
            detail="Insufficient role for ingestion",
        )
    return current_user


def _sanitize_filename(name: str) -> str:
    """Reject unsafe filenames. Returns sanitized name."""
    if not name:
        raise HTTPException(status_code=400, detail="Invalid filename")
    if any(bad in name for bad in ("/", "\\", "\x00")):
        raise HTTPException(status_code=400, detail="Invalid filename")
    if ".." in name:
        raise HTTPException(status_code=400, detail="Invalid filename")
    if any(ord(c) < 32 for c in name):
        raise HTTPException(status_code=400, detail="Invalid filename")
    if len(name) > 255:
        raise HTTPException(status_code=400, detail="Filename too long")

    ext = Path(name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Unsupported file extension")

    lowered = name.lower()
    for kw in _SUSPICIOUS_FILENAME_KEYWORDS:
        if kw in lowered:
            raise HTTPException(
                status_code=400,
                detail="Filename suggests prohibited content (heuristic)",
            )
    return name


@router.post("", response_model=DocumentResponse, status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    current_user: User = Depends(require_document_access),
    db: Session = Depends(get_db),
):
    """Upload a hotel document.

    **Privacy policy — read before uploading:** Do not upload documents
    containing guest personal information, payment card data, staff
    personal information, credentials, API keys, passwords, or
    confidential hotel records not intended for AI processing. The system
    performs filename-based filtering and file-format validation only.
    Document contents are NOT scanned for personal, financial, or
    confidential information in Phase 6.1. Content extraction and
    privacy screening are planned for later phases. Users are responsible
    for ensuring uploads comply with applicable privacy requirements.
    """
    if file is None or not file.filename:
        raise HTTPException(status_code=422, detail="file is required")

    content_type = (file.content_type or "").lower()
    if content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(status_code=415, detail="Unsupported content type")

    safe_name = _sanitize_filename(file.filename)

    ext = Path(safe_name).suffix.lower()
    expected_types = CONTENT_TYPE_BY_EXTENSION.get(ext, set())
    if content_type not in expected_types:
        raise HTTPException(
            status_code=400,
            detail="Extension and content type do not match",
        )

    try:
        stored_filename, total = await save_document(
            hotel_id=current_user.hotel_id,
            original_filename=safe_name,
            upload=file,
            content_type=content_type,
        )
    except OversizedDocumentError:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds {10} MB limit",
        ) from None
    except ContentValidationError:
        raise HTTPException(
            status_code=400,
            detail="File content does not match its declared type",
        ) from None
    except ValueError as exc:
        logger.warning("Path containment failure: %s", type(exc).__name__)
        raise HTTPException(
            status_code=500,
            detail="Document storage failure",
        ) from None
    except OSError as exc:
        logger.warning("Storage I/O failure: %s", type(exc).__name__)
        raise HTTPException(
            status_code=500,
            detail="Document storage failure",
        ) from None

    doc = Document(
        hotel_id=current_user.hotel_id,
        uploaded_by_user_id=current_user.id,
        original_filename=safe_name,
        stored_filename=stored_filename,
        content_type=content_type,
        size_bytes=total,
        status="uploaded",
    )

    try:
        db.add(doc)
        db.commit()
        db.refresh(doc)
    except Exception:
        db.rollback()
        delete_document_file(current_user.hotel_id, stored_filename)
        raise HTTPException(
            status_code=500,
            detail="Failed to save document record",
        ) from None

    return doc


@router.get("", response_model=DocumentListResponse)
async def list_documents(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(require_document_access),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(Document)
        .filter(Document.hotel_id == current_user.hotel_id)
        .order_by(Document.created_at.desc(), Document.id.desc())
        .limit(limit)
        .all()
    )
    items = [DocumentListItemResponse.model_validate(r) for r in rows]
    return DocumentListResponse(items=items, count=len(items))


@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(
    document_id: int,
    current_user: User = Depends(require_document_access),
    db: Session = Depends(get_db),
):
    doc = (
        db.query(Document)
        .filter(
            Document.id == document_id,
            Document.hotel_id == current_user.hotel_id,
        )
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


@router.get("/{document_id}/download")
async def download_document(
    document_id: int,
    current_user: User = Depends(require_document_access),
    db: Session = Depends(get_db),
):
    doc = (
        db.query(Document)
        .filter(
            Document.id == document_id,
            Document.hotel_id == current_user.hotel_id,
        )
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    try:
        path = resolve_document_path(doc.hotel_id, doc.stored_filename)
    except (FileNotFoundError, ValueError):
        logger.warning("Document file not resolvable for id=%s", document_id)
        raise HTTPException(status_code=404, detail="Document not found") from None

    return FileResponse(
        path=str(path),
        media_type=doc.content_type,
        filename=doc.original_filename,
    )



@router.post("/{document_id}/ingest", response_model=ExtractionResponse)
async def ingest_document_endpoint(
    document_id: int,
    current_user: User = Depends(require_ingest_access),
    db: Session = Depends(get_db),
):
    """Trigger text extraction for one document.

    Returns extraction metadata only. The extracted text itself stays in
    the database and is consumed internally by Step 6.3, not exposed here.

    Re-running on an already-extracted document overwrites the previous
    extraction result (idempotent).
    """
    doc = (
        db.query(Document)
        .filter(
            Document.id == document_id,
            Document.hotel_id == current_user.hotel_id,
        )
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    try:
        extraction = ingest_document(db, doc)
    except Exception:
        logger.warning("Ingestion failed for document id=%s", document_id)
        raise HTTPException(status_code=500, detail="Ingestion failed") from None

    return extraction



@router.post("/{document_id}/embed", response_model=EmbedResponse)
async def embed_document_endpoint(
    document_id: int,
    current_user: User = Depends(require_embed_access),
    db: Session = Depends(get_db),
):
    """Generate embeddings for a document's extracted text.

    Requires admin or manager role. Requires successful extraction
    (POST /api/documents/{id}/ingest) to have been run first.

    The extracted text is chunked (1500 chars, 200 overlap), embedded in
    batches of 100 via OpenAI, then persisted atomically. Old embeddings
    are preserved on any provider failure.

    If content_hash + embedding_model already match an existing set,
    returns status="unchanged" without calling the provider.

    Note: this is a synchronous operation. Very large documents may
    exceed the web server's per-request timeout (typical ~30s). No
    partial state is committed — if the server times out, the client
    must re-invoke the endpoint.
    """
    doc = (
        db.query(Document)
        .filter(
            Document.id == document_id,
            Document.hotel_id == current_user.hotel_id,
        )
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    try:
        result = await embed_document(db, doc)
    except EmbeddingServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.safe_message) from None
    except Exception:
        logger.warning("Embedding failed for document id=%s", document_id)
        raise HTTPException(status_code=500, detail="Embedding failed") from None

    return EmbedResponse(
        document_id=doc.id,
        chunk_count=result["chunk_count"],
        embedding_model=settings.embedding_model,
        embedding_dimensions=settings.embedding_dimensions,
        status=result["status"],
    )
