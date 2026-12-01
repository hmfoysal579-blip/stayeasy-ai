"""Long-term memory Pydantic schemas (Step 5.3)."""
import re
from typing import Optional, Literal
from datetime import datetime
from pydantic import BaseModel, Field, field_validator


MAX_CONTENT_LENGTH = 2000


# Conservative heuristics — reject obvious prohibited patterns.
# Not exhaustive. Documented limitation: guest/staff PII in natural
# language that does not follow "field: value" patterns may pass.
SENSITIVE_PATTERNS = [
    (r"\b(?:password|passwd|pwd)\s*[:=]", "password assignment"),
    (r"\bsecret\s*[:=]", "secret assignment"),
    (r"\bapi[_\-\s]?key\s*[:=]", "API key assignment"),
    (r"\bbearer\s+[A-Za-z0-9._\-]{20,}", "bearer token"),
    (r"\bsk-[A-Za-z0-9]{20,}", "provider API key"),
    (r"\b(?:\d{4}[-\s]?){3}\d{4}\b", "credit card number"),
    (r"\bcvv\s*[:=]\s*\d{3,4}", "CVV"),
    (r"\b\d{3}-\d{2}-\d{4}\b", "SSN pattern"),
    (r"\b(?:email|phone|address|passport|ssn)\s*[:=]", "explicit PII field"),
]


class MemoryCreate(BaseModel):
    """Request schema. Owner identity (user_id, hotel_id, created_by_user_id)
    is NEVER accepted from the client — derived from authentication."""
    scope: Literal["user", "hotel"]
    category: Literal["preference", "policy", "note", "other"]
    content: str = Field(..., min_length=1, max_length=MAX_CONTENT_LENGTH)
    source_conversation_id: Optional[int] = Field(None, gt=0)

    @field_validator("content")
    @classmethod
    def _validate_content(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("content must not be blank")
        for pattern, label in SENSITIVE_PATTERNS:
            if re.search(pattern, stripped, re.IGNORECASE):
                raise ValueError(f"content contains prohibited pattern ({label})")
        return stripped


class MemoryResponse(BaseModel):
    """Response schema — exposes user's own record for transparency."""
    id: int
    scope: str
    category: str
    content: str
    source_conversation_id: Optional[int] = None
    created_by_user_id: int
    user_id: Optional[int] = None
    hotel_id: Optional[int] = None
    is_active: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
