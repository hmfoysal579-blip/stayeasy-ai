"""Chat API Pydantic schemas (Step 4.3).

Single-turn chat only. No conversation history is accepted or returned.
Persistence, system prompts, and hotel context belong to Steps 4.4/4.5.
"""
from typing import Optional, List
from datetime import datetime
from pydantic import BaseModel, Field, field_validator
from backend.app.database.schemas.tool_confirmation import PendingConfirmationRef


# Maximum message length in characters. Chosen to be well within the
# context window of every plausible chat model and to bound runaway
# requests. Documented here rather than exposed as a setting to keep
# Step 4.3 scope tight.
MAX_MESSAGE_LENGTH = 8000


class ChatMessageRequest(BaseModel):
    """A single-turn user message."""
    message: str = Field(
        ...,
        min_length=1,
        max_length=MAX_MESSAGE_LENGTH,
        description=f"User message, 1-{MAX_MESSAGE_LENGTH} characters",
    )

    @field_validator("message")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("message must not be empty or whitespace")
        return stripped

    conversation_id: Optional[int] = Field(
        None,
        gt=0,
        description="Optional conversation to append to. Omit to start a new one.",
    )


class SourceReference(BaseModel):
    """Safe document source metadata — no internal IDs, no chunk text."""
    filename: str
    chunk_index: int
    similarity: float


class ChatMessageResponse(BaseModel):
    """AI response. Never contains secrets or raw provider payloads."""
    response: str
    provider: str
    model: str
    conversation_id: int
    sources: Optional[List[SourceReference]] = None
    evidence_status: Optional[str] = None
    pending_confirmations: Optional[List[PendingConfirmationRef]] = None
