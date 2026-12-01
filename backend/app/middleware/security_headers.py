"""Phase 10.4 — Security headers middleware.

Adds standard defense-in-depth HTTP response headers to every response.

Notes:
  - HSTS is intentionally NOT set. This app runs locally over plain HTTP
    during development. Enabling HSTS on http://localhost would break the
    app in browsers that cache the policy. Enable HSTS only when serving
    the app behind HTTPS in production.
  - CSP allows 'unsafe-inline' and 'unsafe-eval' for scripts because
    Vite dev server and Recharts need them. In a production build with
    stricter guarantees, tighten script-src accordingly.
"""
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request


CSP_POLICY = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' 'unsafe-eval'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "font-src 'self' data:; "
    "connect-src 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self';"
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach security headers to every HTTP response."""

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        headers = response.headers
        headers["X-Content-Type-Options"] = "nosniff"
        headers["X-Frame-Options"] = "DENY"
        headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        headers["Permissions-Policy"] = (
            "camera=(), microphone=(), geolocation=(), payment=()"
        )
        headers["Content-Security-Policy"] = CSP_POLICY
        # HSTS intentionally omitted in dev (HTTP) — see module docstring
        return response
