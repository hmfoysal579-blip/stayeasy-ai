"""Phase 7.5 — Audit service unit tests."""
from uuid import uuid4
import pytest

from backend.app.database.models.audit_log import AuditLog
from backend.app.database.models.hotel import Hotel
from backend.app.database.models.user import User
from backend.app.security import hash_password
from backend.app.audit.service import record_event, MAX_METADATA_BYTES


@pytest.fixture(autouse=True)
def _cleanup(db_session):
    yield
    db_session.query(AuditLog).delete()
    db_session.commit()


def _h(db):
    h = Hotel(name="H", code=f"C-{uuid4().hex[:8]}", is_active=True)
    db.add(h); db.commit(); db.refresh(h); return h


def _u(db, hid, role="admin"):
    u = User(username=f"u_{uuid4().hex[:8]}", email=f"{uuid4().hex[:8]}@t.test",
             hashed_password=hash_password("x"), full_name="U",
             role=role, hotel_id=hid, is_active=True)
    db.add(u); db.commit(); db.refresh(u); return u


class TestRecordEvent:
    def test_valid_event_persisted(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        record_event(
            db_session,
            event_type="confirmation.created",
            actor_user=u, hotel_id=u.hotel_id,
            tool_name="room_status_update",
            confirmation_id=42,
            outcome="pending",
            metadata={"summary_title": "Update room 101"},
        )
        db_session.commit()
        rows = db_session.query(AuditLog).all()
        assert len(rows) == 1
        r = rows[0]
        assert r.event_type == "confirmation.created"
        assert r.actor_user_id == u.id
        assert r.hotel_id == h.id
        assert r.tool_name == "room_status_update"
        assert r.confirmation_id == 42
        assert r.outcome == "pending"

    def test_unknown_event_type_rejected(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        result = record_event(
            db_session,
            event_type="nonsense.event",
            actor_user=u, hotel_id=u.hotel_id,
        )
        db_session.commit()
        assert result is None
        assert db_session.query(AuditLog).count() == 0

    def test_unknown_outcome_dropped(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        record_event(
            db_session,
            event_type="confirmation.created",
            actor_user=u, hotel_id=u.hotel_id,
            outcome="nonsense_outcome",
        )
        db_session.commit()
        r = db_session.query(AuditLog).first()
        assert r is not None
        assert r.outcome is None  # dropped silently

    def test_metadata_unknown_keys_dropped(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        record_event(
            db_session,
            event_type="confirmation.created",
            actor_user=u, hotel_id=u.hotel_id,
            metadata={
                "summary_title": "safe",
                "secret_token": "MUST_NOT_BE_STORED",
                "password": "hunter2",
            },
        )
        db_session.commit()
        r = db_session.query(AuditLog).first()
        assert r.metadata_json is not None
        assert "summary_title" in r.metadata_json
        assert "secret_token" not in r.metadata_json
        assert "MUST_NOT_BE_STORED" not in r.metadata_json
        assert "password" not in r.metadata_json
        assert "hunter2" not in r.metadata_json

    def test_metadata_size_bounded(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        huge = "A" * 10000
        record_event(
            db_session,
            event_type="confirmation.created",
            actor_user=u, hotel_id=u.hotel_id,
            metadata={"summary_title": huge},
        )
        db_session.commit()
        r = db_session.query(AuditLog).first()
        assert r.metadata_json is not None
        assert len(r.metadata_json.encode("utf-8")) <= MAX_METADATA_BYTES + 50

    def test_actor_is_trusted_user_object(self, db_session):
        """The actor_user's .id is used, not any client-supplied value."""
        h = _h(db_session); u1 = _u(db_session, h.id); u2 = _u(db_session, h.id)
        record_event(
            db_session,
            event_type="confirmation.created",
            actor_user=u1, hotel_id=u1.hotel_id,
        )
        db_session.commit()
        r = db_session.query(AuditLog).first()
        assert r.actor_user_id == u1.id
        assert r.actor_user_id != u2.id

    def test_actor_none_allowed(self, db_session):
        """System events may have no actor."""
        h = _h(db_session)
        record_event(
            db_session,
            event_type="confirmation.expired",
            actor_user=None, hotel_id=h.id,
            confirmation_id=99,
            outcome="expired",
        )
        db_session.commit()
        r = db_session.query(AuditLog).first()
        assert r.actor_user_id is None
        assert r.hotel_id == h.id


class TestNoSecretLeakage:
    def test_no_password_field_in_model(self, db_session):
        cols = {c.name for c in AuditLog.__table__.columns}
        assert "password" not in cols
        assert "api_key" not in cols
        assert "token" not in cols
        assert "auth_header" not in cols
