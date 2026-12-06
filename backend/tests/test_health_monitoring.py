"""Step 11.5 - monitoring tests: /ready DB check + exception handler."""
import sys
from fastapi.testclient import TestClient

from app.main import app


def _patch_session_local(monkeypatch, replacement):
    """Patch SessionLocal in every module path that exposes it.

    main.py imports `from backend.app.database.session import SessionLocal`
    inside the /ready handler. Tests import the app as `app.main`. Both
    paths may exist in sys.modules depending on how pytest resolves them,
    so patch whichever is present.
    """
    patched = False
    for modname in ("app.database.session", "backend.app.database.session"):
        mod = sys.modules.get(modname)
        if mod is not None and hasattr(mod, "SessionLocal"):
            monkeypatch.setattr(mod, "SessionLocal", replacement)
            patched = True
    if not patched:
        raise RuntimeError(
            "Could not locate session module in sys.modules; "
            "looked for app.database.session and backend.app.database.session"
        )


def test_health_liveness():
    """/health stays a shallow liveness check: 200, no DB access."""
    with TestClient(app) as client:
        r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_health_does_not_call_db(monkeypatch):
    """/health must be a shallow liveness check that does NOT touch the DB."""
    def broken(*a, **kw):
        raise RuntimeError("health must not call the database")
    _patch_session_local(monkeypatch, broken)
    with TestClient(app) as client:
        r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_ready_ok_with_db(monkeypatch):
    """/ready returns 200 when the DB session succeeds."""
    class FakeDB:
        def execute(self, *a, **kw):
            return None
        def close(self):
            return None
    _patch_session_local(monkeypatch, lambda: FakeDB())
    with TestClient(app) as client:
        r = client.get("/ready")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "db": "ok"}


def test_ready_503_when_db_unreachable(monkeypatch):
    """/ready returns 503 with no leaked connection details on DB failure."""
    def broken(*a, **kw):
        raise RuntimeError("db connection refused")
    _patch_session_local(monkeypatch, broken)
    with TestClient(app) as client:
        r = client.get("/ready")
    assert r.status_code == 503
    body = r.json()
    assert body.get("status") == "unhealthy"
    assert body.get("db") == "unreachable"
    text = r.text.lower()
    for bad in ("postgres", "neon", "sqlite", "password", "://", "psycopg"):
        assert bad not in text, f"leaked: {bad}"


def test_ready_no_leak_on_success(monkeypatch):
    """/ready success body never reveals connection info."""
    class FakeDB:
        def execute(self, *a, **kw):
            return None
        def close(self):
            return None
    _patch_session_local(monkeypatch, lambda: FakeDB())
    with TestClient(app) as client:
        r = client.get("/ready")
    text = r.text.lower()
    for bad in ("postgres", "neon", "sqlite", "password", "://", "psycopg"):
        assert bad not in text, f"leaked: {bad}"


def test_unhandled_exception_returns_generic_500():
    """Unexpected exception -> generic 500 body; no stack trace to client."""
    @app.get("/__test_boom_11_5")
    async def _boom():
        raise RuntimeError("deliberate - must never reach client")
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            r = client.get("/__test_boom_11_5")
        assert r.status_code == 500
        assert r.json().get("detail") == "Internal server error"
        assert "deliberate" not in r.text
        assert "RuntimeError" not in r.text
        assert "Traceback" not in r.text
    finally:
        app.router.routes = [
            rt for rt in app.router.routes
            if getattr(rt, "path", None) != "/__test_boom_11_5"
        ]
