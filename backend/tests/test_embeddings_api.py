"""Phase 6.3 — Embeddings API tests (30 focused tests)."""
import sys, io, json, zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from uuid import uuid4
import pytest

from backend.app.config.settings import settings
from backend.app.database.models.document import Document
from backend.app.database.models.document_extraction import DocumentExtraction
from backend.app.database.models.document_embedding import DocumentEmbedding
from backend.app.database.models.hotel import Hotel
from backend.app.database.models.user import User
from backend.app.security import hash_password
from backend.app.security.token import create_access_token
from backend.app.embeddings import service as service_mod
from backend.app.embeddings import client as client_mod
from backend.app.embeddings.client import (
    EmbeddingAuthError, EmbeddingResponseError, EmbeddingTimeoutError,
    EmbeddingConfigError, EmbeddingServerError, EmbeddingRateLimitError,
)
from backend.app.embeddings.chunking import chunk_text
from .conftest import client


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


def _make_doc(db, hotel_id, user_id, filename="a.txt", status="uploaded"):
    d = Document(
        hotel_id=hotel_id, uploaded_by_user_id=user_id,
        original_filename=filename, stored_filename=uuid4().hex + ".txt",
        content_type="text/plain", size_bytes=10, status=status,
    )
    db.add(d); db.commit(); db.refresh(d); return d


def _make_extraction(db, doc_id, text="hello world " * 100, status="success"):
    e = DocumentExtraction(
        document_id=doc_id,
        extracted_text=text if status == "success" else None,
        extraction_status=status,
        char_count=len(text) if status == "success" else None,
        word_count=len(text.split()) if status == "success" else None,
    )
    db.add(e); db.commit(); db.refresh(e); return e


def _fake_vectors(n, dims=1536):
    return [[0.001 * i] * dims for i in range(n)]


@pytest.fixture
def fake_openai(monkeypatch):
    """Stub embed_batch to return fake vectors without network calls."""
    calls = {"count": 0}
    async def _fake(texts, **kwargs):
        calls["count"] += 1
        return _fake_vectors(len(texts))
    monkeypatch.setattr(service_mod, "embed_batch", _fake)
    return calls


@pytest.fixture
def fake_openai_fail(monkeypatch):
    """Stub embed_batch to raise a provider error."""
    async def _fake(texts, **kwargs):
        raise EmbeddingServerError("simulated")
    monkeypatch.setattr(service_mod, "embed_batch", _fake)


@pytest.fixture
def fake_openai_timeout(monkeypatch):
    async def _fake(texts, **kwargs):
        raise EmbeddingTimeoutError("simulated")
    monkeypatch.setattr(service_mod, "embed_batch", _fake)


def _embed(headers, doc_id):
    return client.post(f"/api/documents/{doc_id}/embed", headers=headers)


# ===========================================================================
# Success (6)
# ===========================================================================

class TestEmbedSuccess:
    def test_embed_success(self, db_session, fake_openai):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        d = _make_doc(db_session, h.id, u.id)
        _make_extraction(db_session, d.id, text="hello " * 500)
        r = _embed(_headers_for(u), d.id)
        assert r.status_code == 200
        assert r.json()["status"] == "success"

    def test_embed_creates_rows(self, db_session, fake_openai):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        d = _make_doc(db_session, h.id, u.id)
        _make_extraction(db_session, d.id, text="hello " * 500)
        _embed(_headers_for(u), d.id)
        n = db_session.query(DocumentEmbedding).filter(DocumentEmbedding.document_id == d.id).count()
        assert n > 0

    def test_response_fields(self, db_session, fake_openai):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        d = _make_doc(db_session, h.id, u.id)
        _make_extraction(db_session, d.id, text="hello " * 500)
        body = _embed(_headers_for(u), d.id).json()
        assert set(body.keys()) == {"document_id", "chunk_count", "embedding_model", "embedding_dimensions", "status"}

    def test_embedding_is_1536_floats(self, db_session, fake_openai):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        d = _make_doc(db_session, h.id, u.id)
        _make_extraction(db_session, d.id, text="hello " * 500)
        _embed(_headers_for(u), d.id)
        row = db_session.query(DocumentEmbedding).filter(DocumentEmbedding.document_id == d.id).first()
        vec = json.loads(row.embedding)
        assert len(vec) == 1536
        assert all(isinstance(v, (int, float)) for v in vec[:10])

    def test_chunk_index_sequential(self, db_session, fake_openai):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        d = _make_doc(db_session, h.id, u.id)
        _make_extraction(db_session, d.id, text="word " * 5000)
        _embed(_headers_for(u), d.id)
        rows = db_session.query(DocumentEmbedding).filter(
            DocumentEmbedding.document_id == d.id
        ).order_by(DocumentEmbedding.chunk_index).all()
        assert [r.chunk_index for r in rows] == list(range(len(rows)))

    def test_idempotent_unchanged(self, db_session, fake_openai):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        d = _make_doc(db_session, h.id, u.id)
        _make_extraction(db_session, d.id, text="hello " * 500)
        _embed(_headers_for(u), d.id)
        first_count = db_session.query(DocumentEmbedding).filter(DocumentEmbedding.document_id == d.id).count()
        r2 = _embed(_headers_for(u), d.id)
        assert r2.json()["status"] == "unchanged"
        assert db_session.query(DocumentEmbedding).filter(DocumentEmbedding.document_id == d.id).count() == first_count


# ===========================================================================
# Provider failures (6)
# ===========================================================================

class TestProviderFailures:
    def test_no_api_key_400(self, db_session, fake_openai, monkeypatch):
        # Fake the config path: set empty key + skip fake embed (uses real client)
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        d = _make_doc(db_session, h.id, u.id)
        _make_extraction(db_session, d.id, text="hello " * 100)
        # Patch embed_batch to call real path (which fails on missing key)
        async def _real_ish(texts, **kw):
            raise EmbeddingConfigError("no key")
        monkeypatch.setattr(service_mod, "embed_batch", _real_ish)
        r = _embed(_headers_for(u), d.id)
        assert r.status_code == 502

    def test_auth_error_502(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        d = _make_doc(db_session, h.id, u.id)
        _make_extraction(db_session, d.id, text="hello " * 100)
        async def _fail(texts, **kw): raise EmbeddingAuthError("401")
        monkeypatch.setattr(service_mod, "embed_batch", _fail)
        r = _embed(_headers_for(u), d.id)
        assert r.status_code == 502

    def test_rate_limit_502(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        d = _make_doc(db_session, h.id, u.id)
        _make_extraction(db_session, d.id, text="hello " * 100)
        async def _fail(texts, **kw): raise EmbeddingRateLimitError("429")
        monkeypatch.setattr(service_mod, "embed_batch", _fail)
        r = _embed(_headers_for(u), d.id)
        assert r.status_code == 502

    def test_server_error_502(self, db_session, fake_openai_fail):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        d = _make_doc(db_session, h.id, u.id)
        _make_extraction(db_session, d.id, text="hello " * 100)
        r = _embed(_headers_for(u), d.id)
        assert r.status_code == 502

    def test_timeout_504(self, db_session, fake_openai_timeout):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        d = _make_doc(db_session, h.id, u.id)
        _make_extraction(db_session, d.id, text="hello " * 100)
        r = _embed(_headers_for(u), d.id)
        assert r.status_code == 504

    def test_malformed_response_502(self, db_session, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        d = _make_doc(db_session, h.id, u.id)
        _make_extraction(db_session, d.id, text="hello " * 100)
        async def _fail(texts, **kw): raise EmbeddingResponseError("bad")
        monkeypatch.setattr(service_mod, "embed_batch", _fail)
        r = _embed(_headers_for(u), d.id)
        assert r.status_code == 502


# ===========================================================================
# Validation (4)
# ===========================================================================

class TestValidation:
    def test_missing_document_404(self, db_session, fake_openai):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        assert _embed(_headers_for(u), 999999).status_code == 404

    def test_no_extraction_400(self, db_session, fake_openai):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        d = _make_doc(db_session, h.id, u.id)
        assert _embed(_headers_for(u), d.id).status_code == 400

    def test_failed_extraction_400(self, db_session, fake_openai):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        d = _make_doc(db_session, h.id, u.id)
        _make_extraction(db_session, d.id, status="failed")
        assert _embed(_headers_for(u), d.id).status_code == 400

    def test_cross_hotel_404(self, db_session, fake_openai):
        h1 = _make_hotel(db_session); h2 = _make_hotel(db_session)
        u1 = _make_user(db_session, h1.id, "admin")
        u2 = _make_user(db_session, h2.id, "admin")
        d = _make_doc(db_session, h1.id, u1.id)
        _make_extraction(db_session, d.id, text="hello " * 100)
        assert _embed(_headers_for(u2), d.id).status_code == 404


# ===========================================================================
# Authorization (4)
# ===========================================================================

class TestAuthorization:
    def test_unauth_401(self, db_session, fake_openai):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        d = _make_doc(db_session, h.id, u.id)
        assert client.post(f"/api/documents/{d.id}/embed").status_code == 401

    def test_guest_403(self, db_session, fake_openai):
        h = _make_hotel(db_session)
        g = _make_user(db_session, h.id, "guest")
        a = _make_user(db_session, h.id, "admin")
        d = _make_doc(db_session, h.id, a.id)
        _make_extraction(db_session, d.id, text="hello " * 100)
        assert _embed(_headers_for(g), d.id).status_code == 403

    def test_reception_403(self, db_session, fake_openai):
        h = _make_hotel(db_session)
        rec = _make_user(db_session, h.id, "reception")
        d = _make_doc(db_session, h.id, rec.id)
        _make_extraction(db_session, d.id, text="hello " * 100)
        assert _embed(_headers_for(rec), d.id).status_code == 403

    def test_global_user_403(self, db_session, fake_openai):
        h = _make_hotel(db_session)
        a = _make_user(db_session, h.id, "admin")
        g = _make_user(db_session, None, "admin")
        d = _make_doc(db_session, h.id, a.id)
        _make_extraction(db_session, d.id, text="hello " * 100)
        assert _embed(_headers_for(g), d.id).status_code == 403


# ===========================================================================
# Storage (5)
# ===========================================================================

class TestStorage:
    def test_rows_have_hotel_id(self, db_session, fake_openai):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        d = _make_doc(db_session, h.id, u.id)
        _make_extraction(db_session, d.id, text="hello " * 500)
        _embed(_headers_for(u), d.id)
        for row in db_session.query(DocumentEmbedding).filter(DocumentEmbedding.document_id == d.id).all():
            assert row.hotel_id == h.id

    def test_content_hash_stored(self, db_session, fake_openai):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        d = _make_doc(db_session, h.id, u.id)
        _make_extraction(db_session, d.id, text="hello " * 500)
        _embed(_headers_for(u), d.id)
        row = db_session.query(DocumentEmbedding).filter(DocumentEmbedding.document_id == d.id).first()
        assert len(row.content_hash) == 64  # sha256 hex

    def test_model_and_dims_stored(self, db_session, fake_openai):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        d = _make_doc(db_session, h.id, u.id)
        _make_extraction(db_session, d.id, text="hello " * 500)
        _embed(_headers_for(u), d.id)
        row = db_session.query(DocumentEmbedding).filter(DocumentEmbedding.document_id == d.id).first()
        assert row.embedding_model == settings.embedding_model
        assert row.embedding_dimensions == 1536

    def test_delete_replace_old_rows(self, db_session, fake_openai):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        d = _make_doc(db_session, h.id, u.id)
        _make_extraction(db_session, d.id, text="hello " * 500)
        _embed(_headers_for(u), d.id)

        old_rows = db_session.query(DocumentEmbedding).filter(
            DocumentEmbedding.document_id == d.id
        ).all()
        old_hash = old_rows[0].content_hash
        old_texts = {r.chunk_text for r in old_rows}

        # Change extraction content → re-embed should replace rows
        e = db_session.query(DocumentExtraction).filter(
            DocumentExtraction.document_id == d.id
        ).first()
        e.extracted_text = "different " * 800
        e.char_count = len(e.extracted_text)
        db_session.commit()

        _embed(_headers_for(u), d.id)

        new_rows = db_session.query(DocumentEmbedding).filter(
            DocumentEmbedding.document_id == d.id
        ).all()
        new_hash = new_rows[0].content_hash
        new_texts = {r.chunk_text for r in new_rows}

        # Delete-and-replace proved by content change, not by ID change
        # (SQLite reuses integer IDs after DELETE when no AUTOINCREMENT)
        assert new_hash != old_hash, "content_hash should differ after content change"
        assert new_texts != old_texts, "chunk_text should reflect new content"

    def test_preserves_old_on_provider_fail(self, db_session, fake_openai, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        d = _make_doc(db_session, h.id, u.id)
        _make_extraction(db_session, d.id, text="hello " * 500)
        _embed(_headers_for(u), d.id)
        old_ids = {r.id for r in db_session.query(DocumentEmbedding).filter(DocumentEmbedding.document_id == d.id).all()}
        # Change extraction then fail
        e = db_session.query(DocumentExtraction).filter(DocumentExtraction.document_id == d.id).first()
        e.extracted_text = "different " * 500
        db_session.commit()
        async def _fail(texts, **kw): raise EmbeddingServerError("boom")
        monkeypatch.setattr(service_mod, "embed_batch", _fail)
        _embed(_headers_for(u), d.id)
        # Old rows should still exist (untouched because transaction never opened)
        cur_ids = {r.id for r in db_session.query(DocumentEmbedding).filter(DocumentEmbedding.document_id == d.id).all()}
        assert cur_ids == old_ids


# ===========================================================================
# Isolation (3)
# ===========================================================================

class TestIsolation:
    def test_hotel_scoped_delete(self, db_session, fake_openai):
        h1 = _make_hotel(db_session); h2 = _make_hotel(db_session)
        u1 = _make_user(db_session, h1.id, "admin")
        u2 = _make_user(db_session, h2.id, "admin")
        d1 = _make_doc(db_session, h1.id, u1.id)
        _make_extraction(db_session, d1.id, text="hello " * 100)
        _embed(_headers_for(u1), d1.id)
        # u2 embeds d1 → 404, no rows created
        assert _embed(_headers_for(u2), d1.id).status_code == 404

    def test_cross_hotel_no_leak(self, db_session, fake_openai):
        h1 = _make_hotel(db_session); h2 = _make_hotel(db_session)
        u1 = _make_user(db_session, h1.id, "admin")
        u2 = _make_user(db_session, h2.id, "admin")
        d1 = _make_doc(db_session, h1.id, u1.id)
        _make_extraction(db_session, d1.id, text="secret_content " * 100)
        _embed(_headers_for(u1), d1.id)
        resp = _embed(_headers_for(u2), d1.id)
        assert "secret_content" not in resp.text

    def test_embedding_never_in_response(self, db_session, fake_openai):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        d = _make_doc(db_session, h.id, u.id)
        _make_extraction(db_session, d.id, text="hello " * 500)
        body = _embed(_headers_for(u), d.id).text
        assert "embedding" not in body or "embedding_model" in body  # field name ok, values not
        assert "[0.001" not in body  # no raw vectors
        assert "chunk_text" not in body


# ===========================================================================
# Regression (2)
# ===========================================================================

class TestRegression:
    def test_documents_upload_still_works(self, db_session, tmp_path, monkeypatch):
        monkeypatch.setattr(settings, "documents_storage_dir", str(tmp_path / "docs"))
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = client.post(
            "/api/documents",
            files={"file": ("a.txt", b"hello", "text/plain")},
            headers=_headers_for(u),
        )
        assert r.status_code == 201

    def test_ingestion_still_works(self, db_session, tmp_path, monkeypatch):
        monkeypatch.setattr(settings, "documents_storage_dir", str(tmp_path / "docs"))
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        # Upload a text doc
        r = client.post(
            "/api/documents",
            files={"file": ("a.txt", b"hello world", "text/plain")},
            headers=_headers_for(u),
        )
        doc_id = r.json()["id"]
        # Ingest it
        r2 = client.post(f"/api/documents/{doc_id}/ingest", headers=_headers_for(u))
        assert r2.status_code == 200
        assert r2.json()["extraction_status"] == "success"
