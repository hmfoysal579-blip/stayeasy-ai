"""Phase 6.4 — RAG Pipeline tests (25 focused tests)."""
import sys, json, math
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from uuid import uuid4
import pytest

from backend.app.config.settings import settings
from backend.app.database.models.document import Document
from backend.app.database.models.document_embedding import DocumentEmbedding
from backend.app.database.models.memory_item import MemoryItem
from backend.app.database.models.conversation import Conversation
from backend.app.database.models.message import Message
from backend.app.database.models.hotel import Hotel
from backend.app.database.models.user import User
from backend.app.security import hash_password
from backend.app.security.token import create_access_token
from backend.app.ai.prompts import get_system_prompt
from backend.app.ai.context import CONTEXT_MARKER
from backend.app.ai.rag import (
    retrieve_document_context,
    build_rag_message,
    cosine_similarity,
    MAX_CHUNKS,
    MIN_SIMILARITY,
    MAX_CONTEXT_CHARS,
    QUERY_EMBED_TIMEOUT,
    MAX_CANDIDATES,
)
from backend.app.embeddings.client import EmbeddingError, EmbeddingTimeoutError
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


def _make_doc(db, hotel_id, user_id, filename="a.txt"):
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


# ===========================================================================
# TestCosineSimilarity (3)
# ===========================================================================

class TestCosineSimilarity:
    def test_identical_vectors(self):
        a = [1.0, 2.0, 3.0]
        assert abs(cosine_similarity(a, a) - 1.0) < 1e-9

    def test_orthogonal_vectors(self):
        a = [1.0, 0.0]
        b = [0.0, 1.0]
        assert abs(cosine_similarity(a, b)) < 1e-9

    def test_zero_vector(self):
        assert cosine_similarity([0.0, 0.0], [1.0, 1.0]) == 0.0


# ===========================================================================
# TestRetrievalSuccess (4)
# ===========================================================================

class TestRetrievalSuccess:
    @pytest.mark.asyncio
    async def test_retrieves_relevant_chunk(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        d = _make_doc(db_session, h.id, u.id)
        _make_embedding(db_session, d.id, h.id, "CHECKIN_AT_3PM", [0.5] * 1536)

        async def _fake(texts, **kw):
            return [[0.5] * 1536]
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fake)

        result = await retrieve_document_context(db_session, u, "what time checkin")
        assert result is not None
        assert "CHECKIN_AT_3PM" in result

    @pytest.mark.asyncio
    async def test_ranks_by_similarity(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        d = _make_doc(db_session, h.id, u.id)

        # Query vector: [1, 0, 0, ..., 0]
        query_vec = [1.0] + [0.0] * 1535
        # Chunk A: [1, 0, ...] → sim 1.0
        _make_embedding(db_session, d.id, h.id, "CHUNK_A", query_vec, chunk_index=0)
        # Chunk B: [0.5, sqrt(0.75), 0, ...] → sim 0.5
        chunk_b = [0.5, math.sqrt(0.75)] + [0.0] * 1534
        _make_embedding(db_session, d.id, h.id, "CHUNK_B", chunk_b, chunk_index=1)
        # Chunk C: [0, 1, 0, ...] → sim 0.0
        chunk_c = [0.0, 1.0] + [0.0] * 1534
        _make_embedding(db_session, d.id, h.id, "CHUNK_C", chunk_c, chunk_index=2)

        async def _fake(texts, **kw):
            return [query_vec]
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fake)

        result = await retrieve_document_context(db_session, u, "query")
        assert result is not None
        assert result.index("CHUNK_A") < result.index("CHUNK_B")
        assert "CHUNK_C" not in result

    @pytest.mark.asyncio
    async def test_max_chunks_respected(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        d = _make_doc(db_session, h.id, u.id)

        for i in range(10):
            _make_embedding(db_session, d.id, h.id, f"CHUNK_{i}", [0.5] * 1536, chunk_index=i)

        async def _fake(texts, **kw):
            return [[0.5] * 1536]
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fake)

        result = await retrieve_document_context(db_session, u, "query")
        assert result is not None
        chunk_count = result.count("\n\n---\n\n") + 1
        assert chunk_count == MAX_CHUNKS

    @pytest.mark.asyncio
    async def test_max_context_chars_respected(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        d = _make_doc(db_session, h.id, u.id)

        # 5 chunks each 3000 chars → 3 fit within 10000
        for i in range(5):
            _make_embedding(
                db_session, d.id, h.id, f"CHUNK_{i}_" + "X" * 2990, [0.5] * 1536,
                chunk_index=i,
            )

        async def _fake(texts, **kw):
            return [[0.5] * 1536]
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fake)

        result = await retrieve_document_context(db_session, u, "query")
        assert result is not None
        total_chars = sum(len(t) for t in result.split("\n\n---\n\n"))
        assert total_chars <= MAX_CONTEXT_CHARS


# ===========================================================================
# TestRetrievalFiltering (4)
# ===========================================================================

class TestRetrievalFiltering:
    @pytest.mark.asyncio
    async def test_below_threshold_filtered(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        d = _make_doc(db_session, h.id, u.id)

        # Orthogonal to query → sim 0.0 < 0.30
        _make_embedding(db_session, d.id, h.id, "IRRELEVANT", [0.0, 1.0] + [0.0] * 1534)
        query_vec = [1.0] + [0.0] * 1535

        async def _fake(texts, **kw):
            return [query_vec]
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fake)

        result = await retrieve_document_context(db_session, u, "query")
        assert result is None

    @pytest.mark.asyncio
    async def test_malformed_json_skipped(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        d = _make_doc(db_session, h.id, u.id)

        # Insert bad JSON directly
        bad = DocumentEmbedding(
            document_id=d.id, hotel_id=h.id, chunk_index=0,
            chunk_text="BAD", embedding="not-json",
            embedding_model="m", embedding_dimensions=1536,
            content_hash="a" * 64,
        )
        db_session.add(bad); db_session.commit()

        # Also insert a valid one
        _make_embedding(db_session, d.id, h.id, "GOOD", [0.5] * 1536, chunk_index=1)

        async def _fake(texts, **kw):
            return [[0.5] * 1536]
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fake)

        result = await retrieve_document_context(db_session, u, "query")
        assert result is not None
        assert "GOOD" in result
        assert "BAD" not in result

    @pytest.mark.asyncio
    async def test_wrong_dimensions_skipped(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        d = _make_doc(db_session, h.id, u.id)

        # 100-dim vector — rejected by _is_valid_vector
        _make_embedding(db_session, d.id, h.id, "WRONG_DIM", [0.5] * 100, chunk_index=0)
        _make_embedding(db_session, d.id, h.id, "RIGHT_DIM", [0.5] * 1536, chunk_index=1)

        async def _fake(texts, **kw):
            return [[0.5] * 1536]
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fake)

        result = await retrieve_document_context(db_session, u, "query")
        assert result is not None
        assert "RIGHT_DIM" in result
        assert "WRONG_DIM" not in result

    @pytest.mark.asyncio
    async def test_nan_infinity_skipped(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        d = _make_doc(db_session, h.id, u.id)

        nan_vec = [float("nan")] + [0.5] * 1535
        _make_embedding(db_session, d.id, h.id, "NAN_CHUNK", nan_vec, chunk_index=0)
        _make_embedding(db_session, d.id, h.id, "OK_CHUNK", [0.5] * 1536, chunk_index=1)

        async def _fake(texts, **kw):
            return [[0.5] * 1536]
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fake)

        result = await retrieve_document_context(db_session, u, "query")
        assert result is not None
        assert "OK_CHUNK" in result
        assert "NAN_CHUNK" not in result


# ===========================================================================
# TestRetrievalIsolation (3)
# ===========================================================================

class TestRetrievalIsolation:
    @pytest.mark.asyncio
    async def test_hotel_isolation(self, db_session, monkeypatch):
        h1 = _make_hotel(db_session); h2 = _make_hotel(db_session)
        u1 = _make_user(db_session, h1.id)
        u2 = _make_user(db_session, h2.id)
        d1 = _make_doc(db_session, h1.id, u1.id)
        d2 = _make_doc(db_session, h2.id, u2.id)

        _make_embedding(db_session, d1.id, h1.id, "HOTEL_A_CHUNK", [0.5] * 1536, chunk_index=0)
        _make_embedding(db_session, d2.id, h2.id, "HOTEL_B_CHUNK", [0.5] * 1536, chunk_index=0)

        async def _fake(texts, **kw):
            return [[0.5] * 1536]
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fake)

        # u2 should only see hotel B's chunk
        result = await retrieve_document_context(db_session, u2, "query")
        assert result is not None
        assert "HOTEL_B_CHUNK" in result
        assert "HOTEL_A_CHUNK" not in result

    @pytest.mark.asyncio
    async def test_global_user_returns_none(self, db_session, monkeypatch):
        u = _make_user(db_session, hotel_id=None, role="admin")
        async def _fake(texts, **kw):
            return [[0.5] * 1536]
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fake)
        result = await retrieve_document_context(db_session, u, "query")
        assert result is None

    @pytest.mark.asyncio
    async def test_empty_documents_returns_none(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        async def _fake(texts, **kw):
            return [[0.5] * 1536]
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fake)
        result = await retrieve_document_context(db_session, u, "query")
        assert result is None


# ===========================================================================
# TestRetrievalCandidateCap (1)
# ===========================================================================

class TestRetrievalCandidateCap:
    @pytest.mark.asyncio
    async def test_max_500_candidates(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        d = _make_doc(db_session, h.id, u.id)

        match_vec = [1.0] * 1536
        nomatch_vec = [1.0] + [0.0] * 1535  # sim to [1]*1536 = 1/sqrt(1536) ≈ 0.026 < 0.30

        # 100 "old" chunks (low IDs) with high sim
        old_rows = [DocumentEmbedding(
            document_id=d.id, hotel_id=h.id, chunk_index=i,
            chunk_text=f"old_{i}", embedding=json.dumps(match_vec),
            embedding_model="m", embedding_dimensions=1536,
            content_hash="a" * 64,
        ) for i in range(100)]
        db_session.add_all(old_rows); db_session.commit()

        # 500 "new" chunks (high IDs) with low sim
        new_rows = [DocumentEmbedding(
            document_id=d.id, hotel_id=h.id, chunk_index=100 + i,
            chunk_text=f"new_{i}", embedding=json.dumps(nomatch_vec),
            embedding_model="m", embedding_dimensions=1536,
            content_hash="a" * 64,
        ) for i in range(500)]
        db_session.add_all(new_rows); db_session.commit()

        async def _fake(texts, **kw):
            return [match_vec]
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fake)

        # LIMIT 500 sees only the 500 newest (all "new", all below threshold) → None
        # If LIMIT failed (600 loaded), 100 old high-sim would be returned
        result = await retrieve_document_context(db_session, u, "query")
        assert result is None


# ===========================================================================
# TestRetrievalFailure (3)
# ===========================================================================

class TestRetrievalFailure:
    @pytest.mark.asyncio
    async def test_embedding_failure_returns_none(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        async def _fail(texts, **kw):
            raise EmbeddingError("boom")
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fail)
        result = await retrieve_document_context(db_session, u, "query")
        assert result is None

    @pytest.mark.asyncio
    async def test_embedding_timeout_returns_none(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        async def _fail(texts, **kw):
            raise EmbeddingTimeoutError("timeout")
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fail)
        result = await retrieve_document_context(db_session, u, "query")
        assert result is None

    @pytest.mark.asyncio
    async def test_db_failure_returns_none(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        async def _fake(texts, **kw):
            return [[0.5] * 1536]
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fake)
        def _broken_query(*a, **kw):
            raise RuntimeError("DB error")
        monkeypatch.setattr(db_session, "query", _broken_query)
        result = await retrieve_document_context(db_session, u, "query")
        assert result is None


# ===========================================================================
# TestQueryEmbedding (2)
# ===========================================================================

class TestQueryEmbedding:
    @pytest.mark.asyncio
    async def test_embed_called_with_15s_timeout(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        captured = {}
        async def _fake(texts, **kw):
            captured.update(kw)
            return [[0.5] * 1536]
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fake)
        await retrieve_document_context(db_session, u, "query")
        assert captured.get("timeout") == QUERY_EMBED_TIMEOUT

    @pytest.mark.asyncio
    async def test_empty_query_returns_none(self, db_session):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        assert await retrieve_document_context(db_session, u, "") is None
        assert await retrieve_document_context(db_session, u, "   ") is None


# ===========================================================================
# TestChatIntegration (3)
# ===========================================================================

class TestChatIntegration:
    def test_rag_context_in_messages(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        d = _make_doc(db_session, h.id, u.id)
        _make_embedding(db_session, d.id, h.id, "RAG_CHUNK_TEXT", [0.5] * 1536)

        async def _fake_embed(texts, **kw):
            return [[0.5] * 1536]
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fake_embed)

        captured = {"messages": None}
        class FakeClient:
            response = {"choices": [{"message": {"content": "ok"}}], "model": "m"}
            def __init__(self, *a, **kw): pass
            async def __aenter__(self): return self
            async def __aexit__(self, *a): pass
            async def chat_completion(self, messages, **kw):
                captured["messages"] = messages
                return self.response
        monkeypatch.setattr("backend.app.api.chat.OpenRouterClient", FakeClient)

        r = client.post("/api/chat", json={"message": "what is checkin"}, headers=_headers_for(u))
        assert r.status_code == 200
        contents = " ".join(m["content"] for m in captured["messages"])
        assert "[DOCUMENT CONTEXT" in contents
        assert "RAG_CHUNK_TEXT" in contents

    def test_rag_position_between_memory_and_history(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        d = _make_doc(db_session, h.id, u.id)
        _make_embedding(db_session, d.id, h.id, "RAG_CHUNK", [0.5] * 1536)

        # Insert long-term memory
        mi = MemoryItem(
            scope="user", user_id=u.id, hotel_id=None,
            category="preference", content="LTM_TEXT",
            created_by_user_id=u.id, is_active=True,
        )
        db_session.add(mi); db_session.commit()

        # Insert prior conversation turn
        conv = Conversation(user_id=u.id, hotel_id=u.hotel_id)
        db_session.add(conv); db_session.commit(); db_session.refresh(conv)
        db_session.add(Message(conversation_id=conv.id, role="user", content="HIST_USER"))
        db_session.add(Message(conversation_id=conv.id, role="assistant", content="HIST_ASST"))
        db_session.commit()

        async def _fake_embed(texts, **kw):
            return [[0.5] * 1536]
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fake_embed)

        captured = {"messages": None}
        class FakeClient:
            response = {"choices": [{"message": {"content": "ok"}}], "model": "m"}
            def __init__(self, *a, **kw): pass
            async def __aenter__(self): return self
            async def __aexit__(self, *a): pass
            async def chat_completion(self, messages, **kw):
                captured["messages"] = messages
                return self.response
        monkeypatch.setattr("backend.app.api.chat.OpenRouterClient", FakeClient)

        r = client.post(
            "/api/chat",
            json={"message": "CURRENT_Q", "conversation_id": conv.id},
            headers=_headers_for(u),
        )
        assert r.status_code == 200

        contents = [m["content"] for m in captured["messages"]]
        rag_idx = next(i for i, c in enumerate(contents) if "[DOCUMENT CONTEXT" in c)
        ltm_idx = next(i for i, c in enumerate(contents) if "LTM_TEXT" in c)
        hist_user_idx = contents.index("HIST_USER")
        hist_asst_idx = contents.index("HIST_ASST")
        current_idx = contents.index("CURRENT_Q")

        # Order: system < hotel_ctx < ltm < rag < hist_user < hist_asst < current
        assert contents[0] == get_system_prompt()
        assert ltm_idx < rag_idx
        assert rag_idx < hist_user_idx
        assert hist_user_idx < hist_asst_idx
        assert hist_asst_idx < current_idx

    def test_chat_succeeds_when_rag_fails(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        d = _make_doc(db_session, h.id, u.id)
        _make_embedding(db_session, d.id, h.id, "X", [0.5] * 1536)

        async def _fail(texts, **kw):
            raise EmbeddingError("boom")
        monkeypatch.setattr("backend.app.ai.rag.embed_batch", _fail)

        class FakeClient:
            response = {"choices": [{"message": {"content": "AI_RESP"}}], "model": "m"}
            def __init__(self, *a, **kw): pass
            async def __aenter__(self): return self
            async def __aexit__(self, *a): pass
            async def chat_completion(self, messages, **kw):
                return self.response
        monkeypatch.setattr("backend.app.api.chat.OpenRouterClient", FakeClient)

        r = client.post("/api/chat", json={"message": "q"}, headers=_headers_for(u))
        assert r.status_code == 200
        assert r.json()["response"] == "AI_RESP"


# ===========================================================================
# TestRegression (2)
# ===========================================================================

class TestRegression:
    def test_chat_response_schema_unchanged(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        class FakeClient:
            response = {"choices": [{"message": {"content": "ok"}}], "model": "m"}
            def __init__(self, *a, **kw): pass
            async def __aenter__(self): return self
            async def __aexit__(self, *a): pass
            async def chat_completion(self, messages, **kw):
                return self.response
        monkeypatch.setattr("backend.app.api.chat.OpenRouterClient", FakeClient)

        r = client.post("/api/chat", json={"message": "hi"}, headers=_headers_for(u))
        assert r.status_code == 200
        assert set(r.json().keys()) == {"response", "provider", "model", "conversation_id", "sources", "evidence_status", "pending_confirmations"}

    def test_conversation_persistence_unchanged(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id)
        class FakeClient:
            response = {"choices": [{"message": {"content": "r1"}}], "model": "m"}
            def __init__(self, *a, **kw): pass
            async def __aenter__(self): return self
            async def __aexit__(self, *a): pass
            async def chat_completion(self, messages, **kw):
                return self.response
        monkeypatch.setattr("backend.app.api.chat.OpenRouterClient", FakeClient)

        r = client.post("/api/chat", json={"message": "hi"}, headers=_headers_for(u))
        assert r.status_code == 200
        cid = r.json()["conversation_id"]
        # Two messages persisted
        msgs = db_session.query(Message).filter(Message.conversation_id == cid).all()
        assert len(msgs) == 2
        assert msgs[0].role == "user"
        assert msgs[1].role == "assistant"
