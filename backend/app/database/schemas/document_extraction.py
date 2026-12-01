"""Document extraction response schema (Phase 6.2).

Never includes extracted_text — that content stays in the DB and is
consumed by Step 6.3's embedding pipeline, not exposed via API.
"""
from typing import Optional
from datetime import datetime
from pydantic import BaseModel


class ExtractionResponse(BaseModel):
    """Extraction metadata. Never includes extracted_text."""
    id: int
    document_id: int
    extraction_status: str
    char_count: Optional[int] = None
    word_count: Optional[int] = None
    extraction_error: Optional[str] = None
    extracted_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
