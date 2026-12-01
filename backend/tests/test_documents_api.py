"""Phase 6.1 — Documents API tests (51 focused tests)."""
import sys, io, os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from uuid import uuid4
import pytest

from backend.app.config.settings import settings
from backend.app.database.models.document import Document
from backend.app.database.models.hotel import Hotel
from backend.app.database.models.user import User
from backend.app.security import hash_password
from backend.app.security.token import create_access_token
from backend.app.storage import documents as storage_mod
from .conftest import client


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"


def _minimal_docx_bytes() -> bytes:
    """Build a tiny valid DOCX (zip with the two required entries)."""
    buf = io.BytesIO()
    import zipfile
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml",
                    '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
        zf.writestr("word/document.xml",
                    '<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>')
    return buf.getvalue()


def _headers_for(user):
    return {"Authorization": f"Bearer {create_access_token(data={'sub': str(user.id)})}"}


def _make_hotel(db, name=None):
    h = Hotel(name=name or f"H-{uuid4().hex[:6]}", code=f"C-{uuid4().hex[:8]}", is_active=True)
    db.add(h); db.commit(); db.refresh(h); return h


def _make_user(db, hotel_id=None, role="reception"):
    u = User(
        username=f"u_{uuid4().hex[:8]}",
        email=f"u_{uuid4().hex[:8]}@t.test",
        hashed_password=hash_password("x"),
        full_name="U", role=role, hotel_id=hotel_id, is_active=True,
    )
    db.add(u); db.commit(); db.refresh(u); return u


@pytest.fixture
def temp_storage(tmp_path, monkeypatch):
    """Isolate test uploads to a per-test directory."""
    base = tmp_path / "documents"
    monkeypatch.setattr(settings, "documents_storage_dir", str(base))
    yield base


def _upload(headers, filename, content, content_type):
    return client.post(
        "/api/documents",
        files={"file": (filename, content, content_type)},
        headers=headers,
    )


# ===========================================================================
# 6 — Upload success
# ===========================================================================

class TestUploadSuccess:
    def test_valid_pdf(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "doc.pdf", PDF_BYTES, "application/pdf")
        assert r.status_code == 201

    def test_valid_docx(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "doc.docx", _minimal_docx_bytes(),
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        assert r.status_code == 201

    def test_valid_txt(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "doc.txt", b"hello world", "text/plain")
        assert r.status_code == 201

    def test_valid_md(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "doc.md", b"# Title\nBody", "text/markdown")
        assert r.status_code == 201

    def test_metadata_and_stored_filename(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "orig.pdf", PDF_BYTES, "application/pdf")
        assert r.status_code == 201
        body = r.json()
        assert body["original_filename"] == "orig.pdf"
        assert body["status"] == "uploaded"
        assert "stored_filename" not in body
        assert "hotel_id" not in body
        doc = db_session.query(Document).filter(Document.id == body["id"]).first()
        assert doc.stored_filename != "orig.pdf"
        assert len(doc.stored_filename) == 32 + 4  # uuid hex + .pdf

    def test_actual_file_stored(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "test.pdf", PDF_BYTES, "application/pdf")
        doc_id = r.json()["id"]
        doc = db_session.query(Document).filter(Document.id == doc_id).first()
        p = temp_storage / str(h.id) / doc.stored_filename
        assert p.is_file()
        assert p.read_bytes() == PDF_BYTES


# ===========================================================================
# 10 — Upload validation
# ===========================================================================

class TestUploadValidation:
    def test_missing_file(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = client.post("/api/documents", headers=_headers_for(u))
        assert r.status_code == 422

    def test_unsupported_extension(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "x.exe", b"x", "application/pdf")
        assert r.status_code == 400

    def test_unsupported_mime(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "x.pdf", PDF_BYTES, "application/x-executable")
        assert r.status_code == 415

    def test_extension_mime_mismatch(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "x.pdf", PDF_BYTES, "text/plain")
        assert r.status_code == 400

    def test_invalid_pdf_signature(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "x.pdf", b"NOT A PDF", "application/pdf")
        assert r.status_code == 400
        assert r.json()["detail"] == "File content does not match its declared type"

    def test_invalid_docx_archive(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "x.docx", b"not a zip",
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        assert r.status_code == 400

    def test_docx_missing_required_entry(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        buf = io.BytesIO()
        import zipfile
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("random.txt", "x")  # neither required entry
        r = _upload(_headers_for(u), "x.docx", buf.getvalue(),
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        assert r.status_code == 400

    def test_txt_with_nul(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "x.txt", b"hello\x00world", "text/plain")
        assert r.status_code == 400

    def test_invalid_utf8(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "x.txt", b"\xff\xfe\xfd\xfc", "text/plain")
        assert r.status_code == 400

    def test_suspicious_filename(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "passport-scan.pdf", PDF_BYTES, "application/pdf")
        assert r.status_code == 400


# ===========================================================================
# 3 — Oversized file
# ===========================================================================

class TestOversizedFile:
    def test_exceeds_10mb(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        # Just over 10 MB
        big = b"%PDF-" + b"x" * (10 * 1024 * 1024)
        r = _upload(_headers_for(u), "big.pdf", big, "application/pdf")
        assert r.status_code == 413

    def test_partial_file_cleaned_up(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        big = b"%PDF-" + b"x" * (10 * 1024 * 1024 + 100)
        _upload(_headers_for(u), "big.pdf", big, "application/pdf")
        hotel_dir = temp_storage / str(h.id)
        if hotel_dir.exists():
            files = list(hotel_dir.iterdir())
            assert len(files) == 0

    def test_content_length_not_trusted(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        # Client lies about size; server enforces actual bytes
        big = b"%PDF-" + b"x" * (10 * 1024 * 1024 + 50)
        r = client.post(
            "/api/documents",
            files={"file": ("big.pdf", big, "application/pdf")},
            headers={**_headers_for(u), "Content-Length": "100"},  # lie
        )
        assert r.status_code == 413


# ===========================================================================
# 6 — Authorization
# ===========================================================================

class TestAuthorization:
    def test_unauth_upload(self, temp_storage):
        r = _upload({}, "x.pdf", PDF_BYTES, "application/pdf")
        assert r.status_code == 401

    def test_unauth_list(self, temp_storage):
        assert client.get("/api/documents").status_code == 401

    def test_unauth_detail(self, temp_storage):
        assert client.get("/api/documents/1").status_code == 401

    def test_unauth_download(self, temp_storage):
        assert client.get("/api/documents/1/download").status_code == 401

    def test_guest_403_all_four(self, db_session, temp_storage):
        h = _make_hotel(db_session); g = _make_user(db_session, h.id, "guest")
        hh = _headers_for(g)
        assert _upload(hh, "x.pdf", PDF_BYTES, "application/pdf").status_code == 403
        assert client.get("/api/documents", headers=hh).status_code == 403
        assert client.get("/api/documents/1", headers=hh).status_code == 403
        assert client.get("/api/documents/1/download", headers=hh).status_code == 403

    def test_reception_upload_visible_to_admin(self, db_session, temp_storage):
        h = _make_hotel(db_session)
        rec = _make_user(db_session, h.id, "reception")
        adm = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(rec), "doc.pdf", PDF_BYTES, "application/pdf")
        assert r.status_code == 201
        doc_id = r.json()["id"]
        r2 = client.get(f"/api/documents/{doc_id}", headers=_headers_for(adm))
        assert r2.status_code == 200


# ===========================================================================
# 5 — Hotel isolation
# ===========================================================================

class TestHotelIsolation:
    def test_list_excludes_other_hotel(self, db_session, temp_storage):
        h1 = _make_hotel(db_session); h2 = _make_hotel(db_session)
        u1 = _make_user(db_session, h1.id, "admin")
        u2 = _make_user(db_session, h2.id, "admin")
        _upload(_headers_for(u1), "a.pdf", PDF_BYTES, "application/pdf")
        r = client.get("/api/documents", headers=_headers_for(u2))
        assert r.status_code == 200
        assert r.json()["count"] == 0

    def test_detail_cross_hotel_404(self, db_session, temp_storage):
        h1 = _make_hotel(db_session); h2 = _make_hotel(db_session)
        u1 = _make_user(db_session, h1.id, "admin")
        u2 = _make_user(db_session, h2.id, "admin")
        r = _upload(_headers_for(u1), "a.pdf", PDF_BYTES, "application/pdf")
        doc_id = r.json()["id"]
        r2 = client.get(f"/api/documents/{doc_id}", headers=_headers_for(u2))
        assert r2.status_code == 404

    def test_download_cross_hotel_404(self, db_session, temp_storage):
        h1 = _make_hotel(db_session); h2 = _make_hotel(db_session)
        u1 = _make_user(db_session, h1.id, "admin")
        u2 = _make_user(db_session, h2.id, "admin")
        r = _upload(_headers_for(u1), "a.pdf", PDF_BYTES, "application/pdf")
        doc_id = r.json()["id"]
        r2 = client.get(f"/api/documents/{doc_id}/download", headers=_headers_for(u2))
        assert r2.status_code == 404

    def test_no_metadata_leak_across_hotels(self, db_session, temp_storage):
        h1 = _make_hotel(db_session); h2 = _make_hotel(db_session)
        u1 = _make_user(db_session, h1.id, "admin")
        u2 = _make_user(db_session, h2.id, "admin")
        _upload(_headers_for(u1), "secret.pdf", PDF_BYTES, "application/pdf")
        r = client.get("/api/documents", headers=_headers_for(u2))
        assert "secret.pdf" not in r.text

    def test_query_param_does_not_override_hotel(self, db_session, temp_storage):
        h1 = _make_hotel(db_session); h2 = _make_hotel(db_session)
        u1 = _make_user(db_session, h1.id, "admin")
        u2 = _make_user(db_session, h2.id, "admin")
        _upload(_headers_for(u1), "a.pdf", PDF_BYTES, "application/pdf")
        r = client.get(f"/api/documents?hotel_id={h1.id}", headers=_headers_for(u2))
        # Query param is ignored; still empty
        assert r.json()["count"] == 0


# ===========================================================================
# 4 — Download
# ===========================================================================

class TestDownload:
    def test_success_bytes(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "a.pdf", PDF_BYTES, "application/pdf")
        doc_id = r.json()["id"]
        r2 = client.get(f"/api/documents/{doc_id}/download", headers=_headers_for(u))
        assert r2.status_code == 200
        assert r2.content == PDF_BYTES

    def test_safe_filename_in_header(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "report.pdf", PDF_BYTES, "application/pdf")
        doc_id = r.json()["id"]
        r2 = client.get(f"/api/documents/{doc_id}/download", headers=_headers_for(u))
        assert "attachment" in r2.headers.get("content-disposition", "").lower()
        assert "report.pdf" in r2.headers.get("content-disposition", "")

    def test_missing_file_404(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = _upload(_headers_for(u), "a.pdf", PDF_BYTES, "application/pdf")
        doc_id = r.json()["id"]
        # Delete file from disk
        doc = db_session.query(Document).filter(Document.id == doc_id).first()
        (temp_storage / str(h.id) / doc.stored_filename).unlink()
        r2 = client.get(f"/api/documents/{doc_id}/download", headers=_headers_for(u))
        assert r2.status_code == 404

    def test_path_escape_rejected(self, db_session, temp_storage):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        # Manually craft a document with malicious stored_filename
        doc = Document(
            hotel_id=h.id, uploaded_by_user_id=u.id,
            original_filename="x.pdf", stored_filename="../../etc/passwd",
            content_type="application/pdf", size_bytes=10, status="uploaded",
        )
        db_session.add(doc); db_session.commit(); db_session.refresh(doc)
        r = client.get(f"/api/documents/{doc.id}/download", headers=_headers_for(u))
        assert r.status_code == 404


# ===========================================================================
# 3 — Failure modes
# ===========================================================================

class TestFailureModes:
    def test_write_failure_cleans_up(self, db_session, temp_storage, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        # Make mkdir fail
        def broken_mkdir(*a, **kw):
            raise OSError("simulated")
        monkeypatch.setattr(Path, "mkdir", broken_mkdir)
        r = _upload(_headers_for(u), "x.pdf", PDF_BYTES, "application/pdf")
        assert r.status_code == 500

    def test_db_failure_cleans_file(self, db_session, temp_storage, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        from sqlalchemy.orm import Session as SASession
        orig = SASession.commit
        def broken_commit(self):
            raise RuntimeError("db down")
        monkeypatch.setattr(SASession, "commit", broken_commit)
        r = _upload(_headers_for(u), "x.pdf", PDF_BYTES, "application/pdf")
        monkeypatch.setattr(SASession, "commit", orig)
        assert r.status_code == 500
        # No file left
        hotel_dir = temp_storage / str(h.id)
        if hotel_dir.exists():
            assert len(list(hotel_dir.iterdir())) == 0

    def test_path_containment_failure(self, db_session, temp_storage, monkeypatch):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        def broken_contained(*a, **kw):
            raise ValueError("escape")
        monkeypatch.setattr(storage_mod, "_assert_contained", broken_contained)
        r = _upload(_headers_for(u), "x.pdf", PDF_BYTES, "application/pdf")
        assert r.status_code == 500


# ===========================================================================
# 5 — Regression
# ===========================================================================

class TestRegression:
    def test_auth_still_works(self, db_session):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = client.get("/api/auth/me", headers=_headers_for(u))
        assert r.status_code == 200

    def test_hotel_isolation_still_works(self, db_session):
        h1 = _make_hotel(db_session); h2 = _make_hotel(db_session)
        u1 = _make_user(db_session, h1.id, "admin")
        u2 = _make_user(db_session, h2.id, "admin")
        r = client.get("/api/hotels", headers=_headers_for(u1))
        ids = {x["id"] for x in r.json()}
        assert h2.id not in ids

    def test_chat_still_works(self, db_session, monkeypatch):
        import backend.app.api.chat as chat_mod
        class FakeClient:
            response = {"choices": [{"message": {"content": "r"}}], "model": "m"}
            def __init__(self, *a, **kw): pass
            async def __aenter__(self): return self
            async def __aexit__(self, *a): pass
            async def chat_completion(self, *a, **kw): return self.response
        monkeypatch.setattr(chat_mod, "OpenRouterClient", FakeClient)
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "reception")
        r = client.post("/api/chat", json={"message": "hi"}, headers=_headers_for(u))
        assert r.status_code == 200

    def test_memory_still_works(self, db_session):
        h = _make_hotel(db_session); u = _make_user(db_session, h.id, "admin")
        r = client.get("/api/memory", headers=_headers_for(u))
        assert r.status_code == 200

    def test_document_model_metadata(self):
        from backend.app.database.models.document import Document
        cols = {c.name for c in Document.__table__.columns}
        assert "id" in cols
        assert "hotel_id" in cols
        assert "stored_filename" in cols
        assert "status" in cols
        assert "is_active" not in cols


# ===========================================================================
# 4 — Global user access (Correction 1)
# ===========================================================================

class TestGlobalUserAccess:
    def test_global_user_upload_403(self, db_session, temp_storage):
        g = _make_user(db_session, hotel_id=None, role="admin")
        r = _upload(_headers_for(g), "x.pdf", PDF_BYTES, "application/pdf")
        assert r.status_code == 403

    def test_global_user_list_403(self, db_session, temp_storage):
        g = _make_user(db_session, hotel_id=None, role="admin")
        r = client.get("/api/documents", headers=_headers_for(g))
        assert r.status_code == 403

    def test_global_user_detail_403(self, db_session, temp_storage):
        g = _make_user(db_session, hotel_id=None, role="admin")
        r = client.get("/api/documents/1", headers=_headers_for(g))
        assert r.status_code == 403

    def test_global_user_download_403(self, db_session, temp_storage):
        g = _make_user(db_session, hotel_id=None, role="admin")
        r = client.get("/api/documents/1/download", headers=_headers_for(g))
        assert r.status_code == 403


# ===========================================================================
# 3 — Content inspection (Correction 3, direct service call)
# ===========================================================================

class TestContentInspection:
    def test_invalid_docx_zip_direct(self, tmp_path):
        p = tmp_path / "bad.docx"
        p.write_bytes(b"not a zip")
        with pytest.raises(storage_mod.ContentValidationError):
            storage_mod.inspect_document_content(p, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")

    def test_docx_missing_entries_direct(self, tmp_path):
        p = tmp_path / "bad.docx"
        import zipfile
        with zipfile.ZipFile(p, "w") as zf:
            zf.writestr("random.txt", "x")
        with pytest.raises(storage_mod.ContentValidationError):
            storage_mod.inspect_document_content(p, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")

    def test_txt_nul_direct(self, tmp_path):
        p = tmp_path / "bad.txt"
        p.write_bytes(b"hello\x00world")
        with pytest.raises(storage_mod.ContentValidationError):
            storage_mod.inspect_document_content(p, "text/plain")


# ===========================================================================
# 2 — Storage path safety (Correction 2)
# ===========================================================================

class TestStoragePathSafety:
    def test_relative_path_resolves_under_project_root(self, tmp_path, monkeypatch):
        monkeypatch.setattr(settings, "documents_storage_dir", "data/documents")
        monkeypatch.chdir(tmp_path)
        base = storage_mod.get_storage_base()
        expected = (storage_mod._PROJECT_ROOT / "data" / "documents").resolve()
        assert base == expected
        assert base != (tmp_path / "data" / "documents").resolve()

    def test_symlink_escape_rejected(self, tmp_path, monkeypatch):
        """A path that escapes the base is rejected — via ../ always, and
        via symlink when the OS supports directory symlinks."""
        base = tmp_path / "docs_base"
        base.mkdir()
        hotel_dir = base / "1"
        hotel_dir.mkdir()
        monkeypatch.setattr(settings, "documents_storage_dir", str(base))

        # 1) Path traversal via ../ — always tested
        target_traversal = base / "1" / ".." / ".." / "escaped.txt"
        with pytest.raises(ValueError):
            storage_mod._assert_contained(target_traversal, base)

        # 2) Symlink escape — only if directory symlinks work on this OS
        outside = tmp_path / "outside"
        outside.mkdir()
        try:
            (base / "symlink_hotel").symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            return  # directory symlinks unavailable — traversal test above suffices

        target_symlink = base / "symlink_hotel" / "x.pdf"
        with pytest.raises(ValueError):
            storage_mod._assert_contained(target_symlink, base)
