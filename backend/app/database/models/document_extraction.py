"""Document extraction model (Phase 6.2)."""
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Text, DateTime, ForeignKey, Index,
)
from backend.app.database.base import Base


class DocumentExtraction(Base):
    """Extracted text + status for one document. One-to-one with documents.

    extraction_status lifecycle:
      - 'pending' : row just created, extraction not yet attempted
      - 'success' : extracted_text, char_count, word_count populated
      - 'failed'  : extraction_error populated; extracted_text is NULL

    The documents table's status field stays 'uploaded' (D13). Extraction
    state lives entirely here.
    """

    __tablename__ = "document_extractions"
    __table_args__ = (
        Index("ix_document_extractions_status", "extraction_status"),
    )

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(
        Integer,
        ForeignKey("documents.id"),
        nullable=False,
        unique=True,
        index=True,
    )
    extracted_text = Column(Text, nullable=True)
    char_count = Column(Integer, nullable=True)
    word_count = Column(Integer, nullable=True)
    extraction_status = Column(String(20), nullable=False, default="pending")
    extraction_error = Column(String(500), nullable=True)
    extracted_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )
