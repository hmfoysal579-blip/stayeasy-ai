"""Test configuration and fixtures"""
import os
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient

# All imports use the same project root package ("backend.app...") so that
# each module is loaded exactly once under exactly one name.
from backend.app.database.base import Base
from backend.app.database import get_db
from backend.app.main import app
from backend.app.database.models.user import User
from backend.app.database.models.hotel import Hotel
from backend.app.database.models.room import Room  # noqa: F401 (registers table)
from backend.app.database.models.menu_item import MenuItem  # noqa: F401 (registers table)
from backend.app.database.models.notification import Notification  # noqa: F401 (registers table)
from backend.app.database.models.room_service_order import RoomServiceOrder  # noqa: F401 (registers table)
from backend.app.database.models.room_service_order_item import RoomServiceOrderItem  # noqa: F401 (registers table)
from backend.app.database.models.guest import Guest  # noqa: F401 (registers table)
from backend.app.database.models.reservation import Reservation  # noqa: F401 (registers table)
from backend.app.database.models.memory_item import MemoryItem  # noqa: F401 (registers table)
from backend.app.database.models.document import Document  # noqa: F401 (registers table)
from backend.app.database.models.document_extraction import DocumentExtraction  # noqa: F401 (registers table)
from backend.app.database.models.document_embedding import DocumentEmbedding  # noqa: F401 (registers table)
from backend.app.database.models.conversation import Conversation  # noqa: F401 (registers table)
from backend.app.database.models.tool_confirmation import ToolConfirmation  # noqa: F401 (registers table, Phase 7.4)
from backend.app.database.models.audit_log import AuditLog  # noqa: F401 (registers table, Phase 7.5)
from backend.app.database.models.message import Message  # noqa: F401 (registers table)
from backend.app.security import hash_password
from backend.app.security.token import create_access_token


SQLALCHEMY_DATABASE_URL = "sqlite:///./test.db"

if os.path.exists("./test.db"):
    os.remove("./test.db")

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
)

TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base.metadata.create_all(bind=engine)


def override_get_db():
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db

client = TestClient(app)
@pytest.fixture(autouse=True)
def _reset_rate_limiters():
    """Phase 10.4: reset in-memory rate limiters before/after every test.

    Production rate limits remain fully active — this only ensures
    deterministic test behavior since all tests share a single
    in-process limiter instance.
    """
    try:
        from backend.app.middleware.rate_limit import login_limiter, chat_limiter
        login_limiter.reset()
        chat_limiter.reset()
    except Exception:
        pass
    yield
    try:
        from backend.app.middleware.rate_limit import login_limiter, chat_limiter
        login_limiter.reset()
        chat_limiter.reset()
    except Exception:
        pass



@pytest.fixture
def db_session():
    """Database session fixture - clears tables between tests"""
    session = TestingSessionLocal()
    yield session
    # Delete child rows first (guests/rooms → hotels → users) to satisfy any FK.
    # Phase 6.3 cleanup — DocumentEmbedding BEFORE Document (FK dependency)
    session.query(DocumentEmbedding).delete()
    # Phase 6.2 cleanup — DocumentExtraction BEFORE Document (FK dependency)
    session.query(DocumentExtraction).delete()
    # Phase 6.1 cleanup — Document (FKs to hotels, users)
    session.query(Document).delete()
    # Step 5.3 cleanup — MemoryItem first (FKs to users, hotels, conversations)
    session.query(MemoryItem).delete()
    # Step 5.1 cleanup (children before parents — Message then Conversation,
    # both before User/Hotel/any table they reference)
    session.query(Message).delete()
    session.query(Conversation).delete()
    session.query(Reservation).delete()
    session.query(Guest).delete()
    session.query(RoomServiceOrderItem).delete()
    session.query(RoomServiceOrder).delete()
    session.query(Notification).delete()
    session.query(MenuItem).delete()
    session.query(Room).delete()
    session.query(Hotel).delete()
    session.query(User).delete()
    session.commit()
    session.close()


def _make_user(db_session, username, email, full_name, role, hotel_id=None):
    user = User(
        username=username,
        email=email,
        hashed_password=hash_password("password123"),
        full_name=full_name,
        role=role,
        hotel_id=hotel_id,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def test_admin_user(db_session):
    return _make_user(db_session, "test_admin", "admin@test.com", "Test Admin", "admin")


@pytest.fixture
def test_manager_user(db_session):
    return _make_user(db_session, "test_manager", "manager@test.com", "Test Manager", "manager")


@pytest.fixture
def test_reception_user(db_session):
    return _make_user(db_session, "test_reception", "reception@test.com", "Test Reception", "reception")


@pytest.fixture
def test_housekeeping_user(db_session):
    return _make_user(db_session, "test_housekeeping", "housekeeping@test.com", "Test Housekeeping", "housekeeping")


@pytest.fixture
def test_guest_user(db_session):
    return _make_user(db_session, "test_guest", "guest@test.com", "Test Guest", "guest")


def _token_for(user):
    # Matches backend/app/api/auth.py: sub is str(user.id)
    return create_access_token(data={"sub": str(user.id)})


@pytest.fixture
def admin_token(test_admin_user):
    return _token_for(test_admin_user)


@pytest.fixture
def manager_token(test_manager_user):
    return _token_for(test_manager_user)


@pytest.fixture
def reception_token(test_reception_user):
    return _token_for(test_reception_user)


@pytest.fixture
def housekeeping_token(test_housekeeping_user):
    return _token_for(test_housekeeping_user)


@pytest.fixture
def guest_token(test_guest_user):
    return _token_for(test_guest_user)


@pytest.fixture
def headers_admin(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture
def headers_manager(manager_token):
    return {"Authorization": f"Bearer {manager_token}"}


@pytest.fixture
def headers_reception(reception_token):
    return {"Authorization": f"Bearer {reception_token}"}


@pytest.fixture
def headers_housekeeping(housekeeping_token):
    return {"Authorization": f"Bearer {housekeeping_token}"}
@pytest.fixture
def headers_guest(guest_token):
    return {"Authorization": f"Bearer {guest_token}"}
