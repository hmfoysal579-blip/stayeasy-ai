"""Phase 10.5 — Security hardening integration tests.

Covers Phase 10.4 features that previously had only manual smoke tests:
  - Rate limiting on login and chat endpoints
  - Security headers (CSP, XCTO, XFO, RP, PP)
  - CORS configuration (allowed origins, exposed headers)
  - Secret protection (no secrets in login response or frontend bundle)
"""
import json
from pathlib import Path

import pytest

from backend.app.database.models.user import User
from backend.app.security import hash_password
from backend.app.security.token import create_access_token
from .conftest import client


# ============================================================
# Rate limiting — login
# ============================================================

class TestLoginRateLimit:
    def test_five_attempts_then_429(self):
        codes = []
        for _ in range(6):
            r = client.post(
                "/api/auth/login",
                json={"username": "rl_test_user", "password": "wrong"},
            )
            codes.append(r.status_code)
        assert codes[:5] == [401] * 5, f"Expected 5x401 then 429, got {codes}"
        assert codes[5] == 429, f"Expected 429 on 6th, got {codes[5]}"

    def test_retry_after_header_present(self):
        for _ in range(5):
            client.post(
                "/api/auth/login",
                json={"username": "rl_retry_user", "password": "wrong"},
            )
        r = client.post(
            "/api/auth/login",
            json={"username": "rl_retry_user", "password": "wrong"},
        )
        assert r.status_code == 429
        assert "retry-after" in r.headers
        assert int(r.headers["retry-after"]) >= 1

    def test_429_body_has_helpful_message(self):
        for _ in range(5):
            client.post(
                "/api/auth/login",
                json={"username": "rl_msg_user", "password": "wrong"},
            )
        r = client.post(
            "/api/auth/login",
            json={"username": "rl_msg_user", "password": "wrong"},
        )
        assert r.status_code == 429
        detail = r.json().get("detail", "").lower()
        assert "too many" in detail, f"Expected 'too many', got: {detail}"

    def test_different_usernames_independent(self):
        for _ in range(5):
            client.post(
                "/api/auth/login",
                json={"username": "rl_user_a", "password": "wrong"},
            )
        r_a = client.post(
            "/api/auth/login",
            json={"username": "rl_user_a", "password": "wrong"},
        )
        assert r_a.status_code == 429
        r_b = client.post(
            "/api/auth/login",
            json={"username": "rl_user_b", "password": "wrong"},
        )
        assert r_b.status_code == 401, "User B should not be rate-limited"


# ============================================================
# Rate limiting — chat
# ============================================================

class TestChatRateLimit:
    def test_chat_rate_limit_20_per_minute(self, db_session):
        u = User(
            username="rl_chat_user",
            email="rl_chat@test.com",
            hashed_password=hash_password("x"),
            full_name="RL Chat",
            role="admin",
            hotel_id=None,
            is_active=True,
        )
        db_session.add(u)
        db_session.commit()
        db_session.refresh(u)

        token = create_access_token(data={"sub": str(u.id)})
        headers = {"Authorization": f"Bearer {token}"}

        codes = []
        for _ in range(21):
            r = client.post("/api/chat", json={"message": "hi"}, headers=headers)
            codes.append(r.status_code)

        assert codes[20] == 429, f"Expected 429 on 21st chat, got {codes[20]}"
        assert 429 not in codes[:20], f"Got 429 before 21st: {codes}"


# ============================================================
# Security headers
# ============================================================

class TestSecurityHeaders:
    def test_health_has_all_security_headers(self):
        r = client.get("/health")
        assert r.status_code == 200
        h = r.headers
        assert h.get("x-content-type-options") == "nosniff"
        assert h.get("x-frame-options") == "DENY"
        assert h.get("referrer-policy") == "strict-origin-when-cross-origin"
        assert "camera=()" in h.get("permissions-policy", "")
        assert "default-src" in h.get("content-security-policy", "")

    def test_hsts_absent_in_dev(self):
        r = client.get("/health")
        assert "strict-transport-security" not in r.headers, (
            "HSTS should NOT be set in local dev (plain HTTP)"
        )

    def test_csp_allows_required_sources(self):
        r = client.get("/health")
        csp = r.headers.get("content-security-policy", "")
        assert "script-src 'self'" in csp
        assert "style-src 'self'" in csp
        assert "connect-src 'self'" in csp
        assert "frame-ancestors 'none'" in csp


# ============================================================
# CORS
# ============================================================

class TestCORS:
    def test_allowed_origin_preflight(self):
        r = client.options(
            "/api/auth/login",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        assert r.status_code == 200
        assert r.headers.get("access-control-allow-origin") == "http://localhost:5173"

    def test_disallowed_origin_rejected(self):
        r = client.options(
            "/api/auth/login",
            headers={
                "Origin": "https://evil.example.com",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert r.headers.get("access-control-allow-origin") != "https://evil.example.com"

    def test_actual_request_with_origin_has_cors_header(self):
        r = client.post(
            "/api/auth/login",
            json={"username": "cors_test_user", "password": "wrong"},
            headers={"Origin": "http://localhost:5173"},
        )
        assert r.status_code == 401
        assert r.headers.get("access-control-allow-origin") == "http://localhost:5173"


# ============================================================
# Secret protection
# ============================================================

class TestSecretProtection:
    def test_login_response_has_no_secret_fields(self, db_session):
        u = User(
            username="secret_test_user",
            email="secret@test.com",
            hashed_password=hash_password("password123"),
            full_name="Secret Test",
            role="admin",
            hotel_id=None,
            is_active=True,
        )
        db_session.add(u)
        db_session.commit()

        r = client.post(
            "/api/auth/login",
            json={"username": "secret_test_user", "password": "password123"},
        )
        assert r.status_code == 200
        data = r.json()
        serialized = json.dumps(data).lower()

        assert "access_token" in data or "accesstoken" in serialized

        for forbidden in (
            "hashed_password",
            "password_hash",
            "openrouter",
            "api_key",
            "jwt_secret",
        ):
            assert forbidden not in serialized, f"Leaked: {forbidden}"

    def test_frontend_bundle_no_secrets(self):
        dist = (
            Path(__file__).parent.parent.parent
            / "frontend"
            / "dist"
            / "assets"
        )
        if not dist.exists():
            pytest.skip("Frontend not built (frontend/dist/assets missing)")
        js_files = list(dist.glob("*.js"))
        if not js_files:
            pytest.skip("No compiled JS files found in dist/assets")

        for js in js_files[:5]:
            text = js.read_text(encoding="utf-8", errors="ignore")
            assert "sk-or-v1-" not in text, f"OpenRouter key in {js.name}"
            assert "OPENROUTER_API_KEY=" not in text, f"Env var leaked in {js.name}"
            assert "JWT_SECRET_KEY=" not in text, f"JWT secret leaked in {js.name}"


# ============================================================
# Sanity — legitimate flows still work
# ============================================================

class TestSecurityDidNotBreakNormalFlows:
    def test_health_endpoint_still_works(self):
        assert client.get("/health").status_code == 200

    def test_protected_endpoint_requires_auth(self):
        assert client.get("/api/conversations").status_code in (401, 403)

    def test_invalid_token_rejected(self):
        r = client.get(
            "/api/conversations",
            headers={"Authorization": "Bearer invalid.token.here"},
        )
        assert r.status_code in (401, 403)