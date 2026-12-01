"""Database session management for FastAPI."""

from sqlalchemy.orm import sessionmaker, Session
from backend.app.database.connection import engine

# Create session factory bound to engine
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
    expire_on_commit=False
)


def get_db() -> Session:
    """FastAPI dependency for database sessions.
    
    Usage in routes:
        @app.get("/")
        async def route(db: Session = Depends(get_db)):
            # Use db here
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()