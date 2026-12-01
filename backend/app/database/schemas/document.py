"""Document Pydantic schemas (Phase 6.1)."""
from typing import List
from datetime import datetime
from pydantic import BaseModel


class DocumentResponse(BaseModel):
    """Single-document response (POST 201 + GET-one). Never exposes
    hotel_id, stored_filename, or any storage path."""
    id: int
    original_filename: str
    content_type: str
    size_bytes: int
    status: str
    uploaded_by_user_id: int          # D7 — detail only
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class DocumentListItemResponse(BaseModel):
    """List item response. No uploaded_by_user_id (D7)."""
    id: int
    original_filename: str
    content_type: str
    size_bytes: int
    status: str
    created_at: datetime

    class Config:
        from_attributes = True


class DocumentListResponse(BaseModel):
    items: List[DocumentListItemResponse]
    count: int
