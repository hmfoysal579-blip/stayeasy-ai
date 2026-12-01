"""Database module. Handles SQLAlchemy configuration and session management."""

from backend.app.database.connection import engine
from backend.app.database.base import Base
from backend.app.database.session import SessionLocal, get_db

__all__ = ["engine", "Base", "SessionLocal", "get_db"]
