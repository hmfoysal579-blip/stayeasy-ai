"""Document embedding model (Phase 6.3)."""
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Text, DateTime, ForeignKey, UniqueConstraint, Index,
)
from backend.app.database.base import Base


class DocumentEmbedding(Base):
    """One embedding vector for one chunk of one document.

    Table: document_embeddings

    hotel_id is denormalized from documents for SQL-layer tenant isolation.
    Unique constraint (document_id, chunk_index) prevents duplicates.
    Delete-and-replace: rows for a document are deleted before re-insert.
    """

    __tablename__ = "document_embeddings"
    __table_args__ = (
        UniqueConstraint("document_id", "chunk_index", name="uq_document_embeddings_doc_chunk"),
        Index("ix_document_embeddings_hotel_document", "hotel_id", "document_id"),
        Index("ix_document_embeddings_content_hash", "document_id", "content_hash", "embedding_model"),
    )

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(
        Integer, ForeignKey("documents.id"), nullable=False, index=True
    )
    hotel_id = Column(Integer, ForeignKey("hotels.id"), nullable=False, index=True)
    chunk_index = Column(Integer, nullable=False)
    chunk_text = Column(Text, nullable=False)
    embedding = Column(Text, nullable=False)  # JSON list of floats
    embedding_model = Column(String(100), nullable=False)
    embedding_dimensions = Column(Integer, nullable=False)
    content_hash = Column(String(64), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )
