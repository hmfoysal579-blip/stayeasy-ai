"""Database module. Handles SQLAlchemy configuration and session management."""

from backend.app.database.connection import engine
from backend.app.database.base import Base
from backend.app.database.session import SessionLocal, get_db
from backend.app.database.models import User

__all__ = ["engine", "Base", "SessionLocal", "get_db", "User"]