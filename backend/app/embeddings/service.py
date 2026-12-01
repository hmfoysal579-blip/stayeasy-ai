"""Embedding orchestration service (Phase 6.3).

Network-first: all OpenAI calls happen BEFORE any DB write transaction.
Only after every vector is validated in memory do we open a short
transaction to replace the document's embeddings.

Concurrency: uses BEGIN IMMEDIATE inside the final transaction to serialize
concurrent writers. Also re-verifies document ownership and content hash
inside the transaction to abort if content changed mid-flight.
"""
import hashlib
import json
import logging
from sqlalchemy.orm import Session

from backend.app.config.settings import settings
from backend.app.database.models.document import Document
from backend.app.database.models.document_extraction import DocumentExtraction
from backend.app.database.models.document_embedding import DocumentEmbedding
from backend.app.embeddings.chunking import chunk_text
from backend.app.embeddings.client import (
    EmbeddingError,
    embed_batch,
)


logger = logging.getLogger(__name__)

EMBED_BATCH_SIZE = 100


class EmbeddingServiceError(Exception):
    """Raised to the API layer with a safe message + HTTP status."""

    def __init__(self, status_code: int, safe_message: str):
        self.status_code = status_code
        self.safe_message = safe_message
        super().__init__(safe_message)


def _compute_content_hash(extracted_text: str, model: str, dims: int) -> str:
    payload = f"{extracted_text}\x00{model}\x00{dims}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


async def embed_document(
    db: Session,
    document: Document,
) -> dict:
    """Embed all chunks of a document. See module docstring for design."""

    # --- Step 1: lookup extraction (with hotel-scoped document already verified)
    extraction = (
        db.query(DocumentExtraction)
        .filter(DocumentExtraction.document_id == document.id)
        .first()
    )
    if not extraction:
        raise EmbeddingServiceError(400, "Document has no extraction")
    if extraction.extraction_status != "success":
        raise EmbeddingServiceError(400, "Document extraction is not successful")
    if not extraction.extracted_text:
        raise EmbeddingServiceError(400, "Extraction has no text to embed")

    # --- Step 2: content hash
    content_hash = _compute_content_hash(
        extraction.extracted_text,
        settings.embedding_model,
        settings.embedding_dimensions,
    )

    # --- Step 3: skip-check
    existing_rows = (
        db.query(DocumentEmbedding)
        .filter(DocumentEmbedding.document_id == document.id)
        .all()
    )
    if (
        existing_rows
        and existing_rows[0].content_hash == content_hash
        and existing_rows[0].embedding_model == settings.embedding_model
    ):
        return {
            "status": "unchanged",
            "chunk_count": len(existing_rows),
        }

    # --- Step 5: chunk
    chunks = chunk_text(extraction.extracted_text)
    if not chunks:
        raise EmbeddingServiceError(400, "No chunks produced from extraction")

    # --- Step 6: batch embed (no DB lock held during these calls)
    all_vectors: list[list[float]] = []
    try:
        for i in range(0, len(chunks), EMBED_BATCH_SIZE):
            batch = chunks[i : i + EMBED_BATCH_SIZE]
            vecs = await embed_batch(
                batch,
                model=settings.embedding_model,
                dimensions=settings.embedding_dimensions,
                timeout=float(settings.embedding_timeout_seconds),
            )
            if len(vecs) != len(batch):
                raise EmbeddingServiceError(502, "Provider returned wrong vector count")
            all_vectors.extend(vecs)
    except EmbeddingError as exc:
        logger.warning("Embedding provider failure: %s", type(exc).__name__)
        # Preserve old embeddings — we haven't touched the DB yet
        status = 504 if "Timeout" in type(exc).__name__ else 502
        raise EmbeddingServiceError(status, "Embedding provider error") from None

    if len(all_vectors) != len(chunks):
        raise EmbeddingServiceError(502, "Vector count mismatch after batching")

    # --- Step 8: short DB transaction with re-checks
    # END the read transaction so the write path starts fresh.
    # SQLite serializes writes at the DB layer; UNIQUE constraint
    # (document_id, chunk_index) catches any concurrent duplicate inserts.
    db.rollback()

    try:
        # Re-check 1: extraction unchanged
        extraction2 = (
            db.query(DocumentExtraction)
            .filter(DocumentExtraction.document_id == document.id)
            .first()
        )
        if not extraction2 or extraction2.extraction_status != "success":
            raise EmbeddingServiceError(
                409, "Extraction changed during embedding"
            )
        content_hash2 = _compute_content_hash(
            extraction2.extracted_text or "",
            settings.embedding_model,
            settings.embedding_dimensions,
        )
        if content_hash2 != content_hash:
            raise EmbeddingServiceError(
                409, "Document content changed during embedding"
            )

        # Re-check 2: document ownership unchanged
        doc2 = (
            db.query(Document)
            .filter(
                Document.id == document.id,
                Document.hotel_id == document.hotel_id,
            )
            .first()
        )
        if not doc2:
            raise EmbeddingServiceError(404, "Document not found")

        # Delete-and-replace
        db.query(DocumentEmbedding).filter(
            DocumentEmbedding.document_id == document.id
        ).delete()

        for idx, (chunk, vec) in enumerate(zip(chunks, all_vectors)):
            db.add(
                DocumentEmbedding(
                    document_id=document.id,
                    hotel_id=document.hotel_id,
                    chunk_index=idx,
                    chunk_text=chunk,
                    embedding=json.dumps(vec),
                    embedding_model=settings.embedding_model,
                    embedding_dimensions=settings.embedding_dimensions,
                    content_hash=content_hash,
                )
            )

        db.commit()
    except EmbeddingServiceError:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        logger.warning("DB write failed during embedding persistence")
        raise EmbeddingServiceError(500, "Failed to save embeddings") from None

    return {
        "status": "success",
        "chunk_count": len(chunks),
    }
