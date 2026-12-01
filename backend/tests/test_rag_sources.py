"""Phase 6.5 — RAG source / confidence tests (20 focused tests)."""
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from uuid import uuid4
import pytest

from backend.app.config.settings import settings
from backend.app.database.models.document import Document
from backend.app.database.models.document_embedding import DocumentEmbedding
from backend.app.database.models.hotel import Hotel
from backend.app.database.models.user import User
from backend.app.security import hash_password
from backend.app.security.token import create_access_token
from backend.app.ai.prompts import get_system_prompt
from backend.app.ai.rag import (
    retrieve_document_context,
    retrieve_document_context_with_sources,
    build_rag_message,
    RetrievedChunk,
    RetrievalResult,
    EVIDENCE_SUPPORTED,
    EVIDENCE_NO_CHUNKS,
    EVIDENCE_INSUFFICIENT_SIM,
    EVIDENCE_UNAVAILABLE,
    MIN_SIMILARITY,
)
from backend.app.embeddings.client import EmbeddingError, EmbeddingTimeoutError
from backend.app.schemas.chat import SourceReference
from .conftest import client


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _headers_for(u):
    return {"Authorization": f"Bearer {create_access_token(data={'sub': str(u.id)})}"}


def _make_hotel(db, name=None):
    h = Hotel(name=name or f"H-{uuid4().hex[:6]}", code=f"C-{uuid4().hex[:8]}", is_active=True)
    db.add(h); db.commit(); db.refresh(h); return h


def _make_user(db, hotel_id=None, role="admin"):
    u = User(
        username=f"u_{uuid4().hex[:8]}", email=f"u_{uuid4().hex[:8]}@t.test",
        hashed_password=hash_password("x"), full_name="U", role=role,
        hotel_id=hotel_id, is_active=True,
    )
    db.add(u); db.commit(); db.refresh(u); return u


def _make_doc(db, hotel_id, user_id, filename="notes.txt"):
    d = Document(
        hotel_id=hotel_id, uploaded_by_user_id=user_id,
        original_filename=filename, stored_filename=uuid4().hex + ".txt",
        content_type="text/plain", size_bytes=10, status="uploaded",
    )
    db.add(d); db.commit(); db.refresh(d); return d


def _make_embedding(db, doc_id, hotel_id, chunk_text, vector, chunk_index=0):
    e = DocumentEmbedding(
        document_id=doc_id, hotel_id=hotel_id, chunk_index=chunk_index,
        chunk_text=chunk_text, embedding=json.dumps(vector),
        embedding_model="text-embedding-3-small", embedding_dimensions=1536,
        content_hash="a" * 64,
    )
    db.add(e); db.commit(); db.refresh(e); return e


def _make_chat_fake(monkeypatch):
    """Stub provider and capture messages."""
    captured = {"messages": None}
    class FakeClient:
        response = {"choices": [{"message": {"content": "AI"}}], "model": "m"}
        def __init__(self, *a, **kw): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): pass
        async def chat_completion(self, messages, **kw):
            captured["messages"] = messages
            return self.response
    monkeypatch.setattr("backend.app.api.chat.OpenRouterClient", FakeClient)
    return captured


# ===========================================================================
# TestRetrievedChunkShape (2)
# ===========================================================================

class TestRetrievedChunkShape:
    def test_chunk_has_all_fields(self):
        c = RetrievedChunk(
            document_id=1, chunk_id=10, chunk_index=0,
            filename="notes.txt", similarity=0.85, chunk_text="hello",
        )
        assert c.document_id == 1
        assert c.chunk_id == 10
        assert c.chunk_index == 0
        assert c.filename == "notes.txt"
        assert c.similarity == 0.85
        assert c.chunk_text == "hello"

    def test_retrieval_result_defaults(self):
        r = RetrievalResult()
        assert r.chunks == []
        assert r.evidence_status == EVIDENCE_NO_CHUNKS


# ===========================================================================
# TestEvidenceStatus (6)
# ===========================================================================

class TestEvidenceStatus:
    @pytest.mark.asyncio
    async def test_supported_when_chunks_found(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        d = _make_doc(db_session, h.id, u.id)
        _make_embedding(db_session, d.id, h.id, "CHECKIN_3PM", [0.5] * 1536)
        async def _fake(texts, **kw): return [[0.5] * 1536]
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fake)
        r = await retrieve_document_context_with_sources(db_session, u, "query")
        assert r.evidence_status == EVIDENCE_SUPPORTED
        assert len(r.chunks) == 1

    @pytest.mark.asyncio
    async def test_no_indexed_chunks(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        async def _fake(texts, **kw): return [[0.5] * 1536]
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fake)
        r = await retrieve_document_context_with_sources(db_session, u, "query")
        assert r.evidence_status == EVIDENCE_NO_CHUNKS

    @pytest.mark.asyncio
    async def test_insufficient_similarity(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        d = _make_doc(db_session, h.id, u.id)
        # Orthogonal to query → sim 0.0 < 0.30
        _make_embedding(db_session, d.id, h.id, "IRREL", [0.0, 1.0] + [0.0] * 1534)
        query_vec = [1.0] + [0.0] * 1535
        async def _fake(texts, **kw): return [query_vec]
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fake)
        r = await retrieve_document_context_with_sources(db_session, u, "query")
        assert r.evidence_status == EVIDENCE_INSUFFICIENT_SIM

    @pytest.mark.asyncio
    async def test_unavailable_on_embedding_failure(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        async def _fail(texts, **kw): raise EmbeddingError("boom")
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fail)
        r = await retrieve_document_context_with_sources(db_session, u, "query")
        assert r.evidence_status == EVIDENCE_UNAVAILABLE

    @pytest.mark.asyncio
    async def test_unavailable_on_timeout(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        async def _fail(texts, **kw): raise EmbeddingTimeoutError("timeout")
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fail)
        r = await retrieve_document_context_with_sources(db_session, u, "query")
        assert r.evidence_status == EVIDENCE_UNAVAILABLE

    @pytest.mark.asyncio
    async def test_unavailable_on_db_failure(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        async def _fake(texts, **kw): return [[0.5] * 1536]
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fake)
        def _broken(*a, **kw): raise RuntimeError("DB")
        monkeypatch.setattr(db_session, "query", _broken)
        r = await retrieve_document_context_with_sources(db_session, u, "query")
        assert r.evidence_status == EVIDENCE_UNAVAILABLE


# ===========================================================================
# TestHotelIsolation (2)
# ===========================================================================

class TestHotelIsolation:
    @pytest.mark.asyncio
    async def test_no_cross_hotel_leak(self, db_session, monkeypatch):
        h1 = _make_hotel(db_session); h2 = _make_hotel(db_session)
        u1 = _make_user(db_session, h1.id); u2 = _make_user(db_session, h2.id)
        d1 = _make_doc(db_session, h1.id, u1.id, filename="h1.pdf")
        d2 = _make_doc(db_session, h2.id, u2.id, filename="h2.pdf")
        _make_embedding(db_session, d1.id, h1.id, "H1_TEXT", [0.5] * 1536, 0)
        _make_embedding(db_session, d2.id, h2.id, "H2_TEXT", [0.5] * 1536, 0)
        async def _fake(texts, **kw): return [[0.5] * 1536]
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fake)
        r = await retrieve_document_context_with_sources(db_session, u2, "query")
        assert r.evidence_status == EVIDENCE_SUPPORTED
        assert all("H1" not in c.chunk_text for c in r.chunks)
        assert all("H2" in c.chunk_text for c in r.chunks)

    @pytest.mark.asyncio
    async def test_global_user_isolated(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u_own = _make_user(db_session, h.id)
        d = _make_doc(db_session, h.id, u_own.id, filename="a.txt")
        _make_embedding(db_session, d.id, h.id, "TEXT", [0.5] * 1536)
        g = _make_user(db_session, hotel_id=None, role="admin")
        async def _fake(texts, **kw): return [[0.5] * 1536]
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fake)
        r = await retrieve_document_context_with_sources(db_session, g, "query")
        assert r.evidence_status == EVIDENCE_NO_CHUNKS
        assert r.chunks == []


# ===========================================================================
# TestChatResponseSources (6)
# ===========================================================================

class TestChatResponseSources:
    def test_sources_present_when_supported(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        d = _make_doc(db_session, h.id, u.id, filename="room_service.pdf")
        _make_embedding(db_session, d.id, h.id, "DOC_TEXT_X", [0.5] * 1536)
        async def _fake_emb(texts, **kw): return [[0.5] * 1536]
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fake_emb)
        _make_chat_fake(monkeypatch)
        r = client.post("/api/chat", json={"message": "what is on the menu"},
                        headers=_headers_for(u))
        assert r.status_code == 200
        body = r.json()
        assert body["evidence_status"] == "supported"
        assert isinstance(body["sources"], list)
        assert len(body["sources"]) == 1
        assert body["sources"][0]["filename"] == "room_service.pdf"
        assert body["sources"][0]["chunk_index"] == 0
        assert abs(body["sources"][0]["similarity"] - 1.0) < 1e-6

    def test_sources_only_safe_fields(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        d = _make_doc(db_session, h.id, u.id)
        _make_embedding(db_session, d.id, h.id, "TEXT", [0.5] * 1536)
        async def _fake(texts, **kw): return [[0.5] * 1536]
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fake)
        _make_chat_fake(monkeypatch)
        body = client.post("/api/chat", json={"message": "q"},
                           headers=_headers_for(u)).json()
        src = body["sources"][0]
        assert set(src.keys()) == {"filename", "chunk_index", "similarity"}

    def test_no_chunk_text_in_sources(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        d = _make_doc(db_session, h.id, u.id)
        _make_embedding(db_session, d.id, h.id, "SHOULD_NOT_LEAK_INTO_SOURCES", [0.5] * 1536)
        async def _fake(texts, **kw): return [[0.5] * 1536]
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fake)
        _make_chat_fake(monkeypatch)
        body = client.post("/api/chat", json={"message": "q"},
                           headers=_headers_for(u)).json()
        serialized = json.dumps(body["sources"])
        assert "SHOULD_NOT_LEAK_INTO_SOURCES" not in serialized

    def test_no_internal_ids_in_sources(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        d = _make_doc(db_session, h.id, u.id)
        _make_embedding(db_session, d.id, h.id, "TEXT", [0.5] * 1536)
        async def _fake(texts, **kw): return [[0.5] * 1536]
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fake)
        _make_chat_fake(monkeypatch)
        body = client.post("/api/chat", json={"message": "q"},
                           headers=_headers_for(u)).json()
        src = body["sources"][0]
        assert "document_id" not in src
        assert "chunk_id" not in src
        assert "hotel_id" not in src
        assert "uploaded_by_user_id" not in src
        assert "stored_filename" not in src

    def test_sources_match_retrieved_count(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        d = _make_doc(db_session, h.id, u.id)
        for i in range(3):
            _make_embedding(db_session, d.id, h.id, f"T{i}", [0.5] * 1536, chunk_index=i)
        async def _fake(texts, **kw): return [[0.5] * 1536]
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fake)
        _make_chat_fake(monkeypatch)
        body = client.post("/api/chat", json={"message": "q"},
                           headers=_headers_for(u)).json()
        assert len(body["sources"]) == 3
        indices = sorted(s["chunk_index"] for s in body["sources"])
        assert indices == [0, 1, 2]

    def test_sources_none_for_global_user(self, db_session, monkeypatch):
        g = _make_user(db_session, hotel_id=None, role="admin")
        _make_chat_fake(monkeypatch)
        body = client.post("/api/chat", json={"message": "q"},
                           headers=_headers_for(g)).json()
        assert body["sources"] is None
        assert body["evidence_status"] is None


# ===========================================================================
# TestChatResponseEvidenceStatus (3)
# ===========================================================================

class TestChatResponseEvidenceStatus:
    def test_insufficient_similarity_in_response(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        d = _make_doc(db_session, h.id, u.id)
        _make_embedding(db_session, d.id, h.id, "IRREL", [0.0, 1.0] + [0.0] * 1534)
        async def _fake(texts, **kw): return [[1.0] + [0.0] * 1535]
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fake)
        _make_chat_fake(monkeypatch)
        body = client.post("/api/chat", json={"message": "q"},
                           headers=_headers_for(u)).json()
        assert body["evidence_status"] == "insufficient_similarity"
        assert body["sources"] == []

    def test_no_indexed_chunks_in_response(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        async def _fake(texts, **kw): return [[0.5] * 1536]
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fake)
        _make_chat_fake(monkeypatch)
        body = client.post("/api/chat", json={"message": "q"},
                           headers=_headers_for(u)).json()
        assert body["evidence_status"] == "no_indexed_chunks"
        assert body["sources"] == []

    def test_unavailable_on_embedding_failure_in_response(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        async def _fail(texts, **kw): raise EmbeddingError("boom")
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fail)
        _make_chat_fake(monkeypatch)
        body = client.post("/api/chat", json={"message": "q"},
                           headers=_headers_for(u)).json()
        assert body["evidence_status"] == "unavailable"
        assert body["sources"] == []


# ===========================================================================
# TestBackwardCompat (2)
# ===========================================================================

class TestBackwardCompat:
    def test_original_response_fields_preserved(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        _make_chat_fake(monkeypatch)
        body = client.post("/api/chat", json={"message": "hi"},
                           headers=_headers_for(u)).json()
        assert "response" in body
        assert "provider" in body
        assert "model" in body
        assert "conversation_id" in body

    def test_provider_failure_unchanged(self, db_session, monkeypatch):
        from backend.app.ai.exceptions import OpenRouterServerError
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        class FakeClient:
            def __init__(self, *a, **kw): pass
            async def __aenter__(self): return self
            async def __aexit__(self, *a): pass
            async def chat_completion(self, messages, **kw):
                raise OpenRouterServerError("down")
        monkeypatch.setattr("backend.app.api.chat.OpenRouterClient", FakeClient)
        r = client.post("/api/chat", json={"message": "hi"},
                        headers=_headers_for(u))
        assert r.status_code == 502


# ===========================================================================
# TestRegression (1)
# ===========================================================================

class TestRegression:
    @pytest.mark.asyncio
    async def test_phase_6_4_interface_still_works(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        d = _make_doc(db_session, h.id, u.id)
        _make_embedding(db_session, d.id, h.id, "COMPAT_TEST", [0.5] * 1536)
        async def _fake(texts, **kw): return [[0.5] * 1536]
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fake)
        result = await retrieve_document_context(db_session, u, "query")
        assert isinstance(result, str)
        assert "COMPAT_TEST" in result
