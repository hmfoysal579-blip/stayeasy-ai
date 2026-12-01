"""SQLAlchemy database engine configuration."""

from sqlalchemy import create_engine, Engine
from backend.app.config.settings import settings
import os

# Create database directory if it doesn't exist
db_url = settings.database_url
if db_url.startswith("sqlite:///./"):
    db_path = db_url.replace("sqlite:///./", "")
    db_directory = os.path.dirname(db_path)
    if db_directory:
        os.makedirs(db_directory, exist_ok=True)

# Create SQLAlchemy engine with pool_pre_ping for connection health checks
engine: Engine = create_engine(
    settings.database_url,
    echo=settings.debug,
    pool_pre_ping=True,
    connect_args={"check_same_thread": False} if "sqlite" in settings.database_url else {}
)