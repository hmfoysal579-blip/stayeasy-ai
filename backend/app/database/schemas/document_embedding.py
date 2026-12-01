"""Document embedding response schemas (Phase 6.3).

Never exposes the vector contents or extracted text.
"""
from pydantic import BaseModel


class EmbedResponse(BaseModel):
    """Embedding operation result. Metadata only."""
    document_id: int
    chunk_count: int
    embedding_model: str
    embedding_dimensions: int
    status: str
