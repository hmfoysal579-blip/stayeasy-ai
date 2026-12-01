"""StayEasy.ai FastAPI application entry point."""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.app.config.settings import get_settings
from backend.app.api import api_router
from backend.app.middleware import SecurityHeadersMiddleware

# ============================================================================
# LOGGING & PRODUCTION VALIDATION (Step 11.1)
# ============================================================================

def _setup_logging() -> None:
    """Configure structured logging — no-op if handlers already exist.

    Development: INFO with timestamps, SQL logs visible.
    Testing:     INFO with timestamps, SQL logs visible.
    Production:  INFO with timestamps, SQL + httpx suppressed to WARNING.
                 No request bodies or sensitive values are ever logged.
    """
    root = logging.getLogger()
    if root.handlers:
        return  # Already configured (e.g. by pytest or a parent process)
    settings_local = get_settings()
    level = logging.DEBUG if (settings_local.debug and settings_local.is_development()) else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)-5s [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    if settings_local.is_production():
        # Suppress verbose SQL and raw HTTP traces in production logs
        logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
        logging.getLogger("httpx").setLevel(logging.WARNING)


_setup_logging()

# Fail-fast: validate production config only when APP_ENV=production.
# In development and testing this block never runs.
_settings_for_validation = get_settings()
if _settings_for_validation.is_production():
    try:
        _settings_for_validation.validate_production_ready()
    except ValueError as exc:
        raise RuntimeError(
            f"Production configuration invalid: {exc}"
        ) from exc
# Create FastAPI application
settings = get_settings()
app = FastAPI(
    title=settings.app_name,
    description="Hotel Management System with AI Integration",
    version="0.1.0"
)

# ============================================================================
# CORS MIDDLEWARE
# ============================================================================

# Phase 10.4: tightened CORS — explicit methods and headers only.
# All origins come from settings.cors_origins (env-configurable, never "*").
# OPTIONS is required for CORS preflight; the rest are the only methods
# the frontend actually uses.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "Accept",
        "Origin",
        "X-Requested-With",
    ],
    expose_headers=["Retry-After"],   # lets browser read retry-after from 429
    max_age=600,                       # cache preflight for 10 min
)

# ============================================================================
# ROOT ENDPOINTS
# ============================================================================

app.add_middleware(SecurityHeadersMiddleware)

@app.get("/", tags=["Health"])
async def root():
    """Root endpoint. Indicates backend is running."""
    return {"message": "StayEasy.ai backend is running"}


@app.get("/health", tags=["Health"])
async def health():
    """Health check endpoint."""
    return {"status": "ok"}


# ============================================================================
# INCLUDE ROUTERS
# ============================================================================

app.include_router(api_router)