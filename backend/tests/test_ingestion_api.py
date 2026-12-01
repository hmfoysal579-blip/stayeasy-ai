"""Phase 6.2 — Ingestion API tests (35 focused tests)."""
import sys, io, zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from uuid import uuid4
import pytest

from backend.app.config.settings import settings
from backend.app.database.models.document import Document
from backend.app.database.models.document_extraction import DocumentExtraction
from backend.app.database.models.hotel import Hotel
from backend.app.database.models.user import User
from backend.app.security import hash_password
from backend.app.security.token import create_access_token
from backend.app.ingestion.extractors import (
    MAX_EXTRACTED_CHARS,
    ExtractionError,
    extract_for_content_type,
)
from backend.app.ingestion import service as svc_mod
from .conftest import client


PDF_OK = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"


def _minimal_docx():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("word/document.xml", "<document>hi</document>")
    return buf.getvalue()


def _headers_for(u):
    return {"Authorization": f"Bearer {create_access_token(data={'sub': str(u.id)})}"}


def _make_hotel(db, name=None):
    h = Hotel(name=name or f"H-{uuid4().hex[:6]}", code=f"C-{uuid4().hex[:8]}", is_active=True)
    db.add(h); db.commit(); db.refresh(h); return h


def _make_user(db, hotel_id=None, role="admin"):
    u = User(
        username=f"u_{uuid4().hex[:8]}",
        email=f"u_{uuid4().hex[:8]}@t.test",
        hashed_password=hash_password("x"),
        full_name="U", role=role, hotel_id=hotel_id, is_active=True,
    )
    db.add(u); db.commit(); db.refresh(u); return u


@pytest.fixture
def temp_storage(tmp_path, monkeypatch):
    base = tmp_path / "documents"
    monkeypatch.setattr(settings, "documents_storage_dir", str(base))
    yield base


def _upload(headers, filename, content, ctype):
    return client.post("/api/documents", files={"file": (filename, content, ctype)}, headers=headers)


def _ingest(headers, doc_id):
    return client.post(f"/api/documents/{doc_id}/ingest", headers=headers)


# ===========================================================================
# Success (8)
# ===========================================================================

class TestIngestionSuccess:
    def test_ingest_pdf_success(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "a.pdf", PDF_OK, "application/pdf")
        assert _ingest(_headers_for(u), r.json()["id"]).status_code == 200

    def test_ingest_txt_success(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "a.txt", b"hello world", "text/plain")
        resp = _ingest(_headers_for(u), r.json()["id"])
        assert resp.status_code == 200
        assert resp.json()["extraction_status"] == "success"

    def test_ingest_md_success(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "a.md", b"# Hello\nbody", "text/markdown")
        resp = _ingest(_headers_for(u), r.json()["id"])
        assert resp.json()["extraction_status"] == "success"

    def test_ingest_docx_success(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "a.docx", _minimal_docx(),
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        resp = _ingest(_headers_for(u), r.json()["id"])
        assert resp.status_code == 200

    def test_response_has_expected_fields(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "a.txt", b"hello", "text/plain")
        body = _ingest(_headers_for(u), r.json()["id"]).json()
        assert "id" in body
        assert "document_id" in body
        assert "extraction_status" in body
        assert "char_count" in body
        assert "word_count" in body
        assert "extraction_error" in body
        assert "extracted_at" in body

    def test_char_count(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "a.txt", b"hello world", "text/plain")
        body = _ingest(_headers_for(u), r.json()["id"]).json()
        assert body["char_count"] == 11

    def test_word_count(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "a.txt", b"hello world", "text/plain")
        body = _ingest(_headers_for(u), r.json()["id"]).json()
        assert body["word_count"] == 2

    def test_extracted_at_set(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "a.txt", b"hi", "text/plain")
        body = _ingest(_headers_for(u), r.json()["id"]).json()
        assert body["extracted_at"] is not None


# ===========================================================================
# Failures (10)
# ===========================================================================

class TestIngestionFailures:
    def test_corrupt_pdf_failed(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "bad.pdf", b"%PDF-1.4\n%%EOF", "application/pdf")
        body = _ingest(_headers_for(u), r.json()["id"]).json()
        assert body["extraction_status"] == "failed"

    def test_empty_docx_failed(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("[Content_Types].xml", "<Types/>")
            zf.writestr("word/document.xml", "<document/>")
        r = _upload(_headers_for(u), "empty.docx", buf.getvalue(),
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        body = _ingest(_headers_for(u), r.json()["id"]).json()
        assert body["extraction_status"] == "failed"

    def test_empty_txt_failed(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "empty.txt", b"   ", "text/plain")
        body = _ingest(_headers_for(u), r.json()["id"]).json()
        assert body["extraction_status"] == "failed"

    def test_missing_file_on_disk_failed(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "a.txt", b"hello", "text/plain")
        doc = db_session.query(Document).filter(Document.id == r.json()["id"]).first()
        (temp_storage / str(h.id) / doc.stored_filename).unlink()
        body = _ingest(_headers_for(u), doc.id).json()
        assert body["extraction_status"] == "failed"

    def test_failure_persists_safe_error(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "empty.txt", b"   ", "text/plain")
        body = _ingest(_headers_for(u), r.json()["id"]).json()
        assert body["extraction_error"]
        # No paths or stack traces
        assert "/" not in body["extraction_error"]
        assert "Traceback" not in body["extraction_error"]

    def test_rerun_on_success_updates_row(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "a.txt", b"hello", "text/plain")
        _ingest(_headers_for(u), r.json()["id"])
        _ingest(_headers_for(u), r.json()["id"])
        # Still exactly one row
        n = db_session.query(DocumentExtraction).filter(
            DocumentExtraction.document_id == r.json()["id"]
        ).count()
        assert n == 1

    def test_retry_after_failure_updates_row(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "empty.txt", b"   ", "text/plain")
        _ingest(_headers_for(u), r.json()["id"])  # fails
        _ingest(_headers_for(u), r.json()["id"])  # fails again
        n = db_session.query(DocumentExtraction).filter(
            DocumentExtraction.document_id == r.json()["id"]
        ).count()
        assert n == 1

    def test_oversized_extraction_failed(self, tmp_path):
        # Direct extractor test — no upload needed
        p = tmp_path / "huge.txt"
        p.write_text("x" * (MAX_EXTRACTED_CHARS + 100))
        with pytest.raises(ExtractionError):
            extract_for_content_type(p, "text/plain")

    def test_no_duplicate_on_multiple_ingests(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "a.txt", b"hello", "text/plain")
        for _ in range(3):
            _ingest(_headers_for(u), r.json()["id"])
        n = db_session.query(DocumentExtraction).filter(
            DocumentExtraction.document_id == r.json()["id"]
        ).count()
        assert n == 1

    def test_extracted_text_not_in_response(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "a.txt", b"hello", "text/plain")
        body = _ingest(_headers_for(u), r.json()["id"]).json()
        assert "extracted_text" not in body


# ===========================================================================
# Authorization (6)
# ===========================================================================

class TestIngestionAuthorization:
    def test_unauth_401(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "a.txt", b"hello", "text/plain")
        assert client.post(f"/api/documents/{r.json()['id']}/ingest").status_code == 401

    def test_guest_403(self, db_session, temp_storage):
        h = _make_hotel(db_session)
        admin = _make_user(db_session, h.id, "admin")
        guest = _make_user(db_session, h.id, "guest")
        r = _upload(_headers_for(admin), "a.txt", b"hello", "text/plain")
        assert _ingest(_headers_for(guest), r.json()["id"]).status_code == 403

    def test_global_user_403(self, db_session, temp_storage):
        h = _make_hotel(db_session)
        admin = _make_user(db_session, h.id, "admin")
        g = _make_user(db_session, hotel_id=None, role="admin")
        r = _upload(_headers_for(admin), "a.txt", b"hello", "text/plain")
        assert _ingest(_headers_for(g), r.json()["id"]).status_code == 403

    def test_reception_403(self, db_session, temp_storage):
        h = _make_hotel(db_session)
        rec = _make_user(db_session, h.id, "reception")
        admin = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(rec), "a.txt", b"hello", "text/plain")
        assert _ingest(_headers_for(rec), r.json()["id"]).status_code == 403

    def test_admin_200(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "a.txt", b"hello", "text/plain")
        assert _ingest(_headers_for(u), r.json()["id"]).status_code == 200

    def test_manager_200(self, db_session, temp_storage):
        h = _make_hotel(db_session); m = _make_user(db_session, h.id, "manager")
        r = _upload(_headers_for(m), "a.txt", b"hello", "text/plain")
        assert _ingest(_headers_for(m), r.json()["id"]).status_code == 200


# ===========================================================================
# Hotel isolation (5)
# ===========================================================================

class TestIngestionHotelIsolation:
    def test_cannot_ingest_other_hotel_doc(self, db_session, temp_storage):
        h1 = _make_hotel(db_session); h2 = _make_hotel(db_session)
        u1 = _make_user(db_session, h1.id, "admin")
        u2 = _make_user(db_session, h2.id, "admin")
        r = _upload(_headers_for(u1), "a.txt", b"hello", "text/plain")
        assert _ingest(_headers_for(u2), r.json()["id"]).status_code == 404

    def test_cross_hotel_404(self, db_session, temp_storage):
        h1 = _make_hotel(db_session); h2 = _make_hotel(db_session)
        u1 = _make_user(db_session, h1.id, "admin")
        u2 = _make_user(db_session, h2.id, "admin")
        r = _upload(_headers_for(u1), "a.txt", b"hello", "text/plain")
        resp = _ingest(_headers_for(u2), r.json()["id"])
        assert resp.status_code == 404
        # Cross-hotel extraction row not created
        assert db_session.query(DocumentExtraction).count() == 0

    def test_other_hotel_doc_unaffected(self, db_session, temp_storage):
        h1 = _make_hotel(db_session); h2 = _make_hotel(db_session)
        u1 = _make_user(db_session, h1.id, "admin")
        u2 = _make_user(db_session, h2.id, "admin")
        r = _upload(_headers_for(u1), "a.txt", b"hello", "text/plain")
        _ingest(_headers_for(u2), r.json()["id"])
        # Document still uploaded, no extraction
        assert db_session.query(DocumentExtraction).count() == 0

    def test_extraction_row_scoped_to_hotel(self, db_session, temp_storage):
        h1 = _make_hotel(db_session); h2 = _make_hotel(db_session)
        u1 = _make_user(db_session, h1.id, "admin")
        u2 = _make_user(db_session, h2.id, "admin")
        r = _upload(_headers_for(u1), "a.txt", b"hello", "text/plain")
        _ingest(_headers_for(u1), r.json()["id"])
        # H2 admin cannot see H1 extraction via ingest of H1 doc
        resp = _ingest(_headers_for(u2), r.json()["id"])
        assert resp.status_code == 404

    def test_no_cross_hotel_leak(self, db_session, temp_storage):
        h1 = _make_hotel(db_session); h2 = _make_hotel(db_session)
        u1 = _make_user(db_session, h1.id, "admin")
        u2 = _make_user(db_session, h2.id, "admin")
        r = _upload(_headers_for(u1), "cross_leak_test.txt", b"SECRET_DATA", "text/plain")
        _ingest(_headers_for(u1), r.json()["id"])
        resp = _ingest(_headers_for(u2), r.json()["id"])
        assert "SECRET_DATA" not in resp.text


# ===========================================================================
# Response safety (3)
# ===========================================================================

class TestResponseSafety:
    def test_no_extracted_text_in_body(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "a.txt", b"hello world", "text/plain")
        body = _ingest(_headers_for(u), r.json()["id"]).json()
        assert "extracted_text" not in body

    def test_no_paths_in_body(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "a.txt", b"hello", "text/plain")
        body = _ingest(_headers_for(u), r.json()["id"]).json()
        text = str(body)
        assert "data/documents" not in text
        assert "data\\documents" not in text

    def test_no_internal_error_in_body(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "empty.txt", b"   ", "text/plain")
        body = _ingest(_headers_for(u), r.json()["id"]).json()
        assert "Traceback" not in str(body)


# ===========================================================================
# Regression (3)
# ===========================================================================

class TestRegression:
    def test_upload_still_works(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "a.txt", b"hello", "text/plain")
        assert r.status_code == 201

    def test_list_still_works(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        assert client.get("/api/documents", headers=_headers_for(u)).status_code == 200

    def test_download_still_works(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "a.txt", b"hello", "text/plain")
        assert client.get(f"/api/documents/{r.json()['id']}/download", headers=_headers_for(u)).status_code == 200
