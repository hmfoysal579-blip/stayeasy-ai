"""Step 11.6 — focused tests for cross-tenant isolation in api/users.py."""
from fastapi.testclient import TestClient

# Match conftest's import path (backend.app.*) so we use the SAME app object;
# conftest has already attached `app.dependency_overrides[get_db]`.
from backend.app.main import app
from backend.app.database.models.user import User
from backend.app.database.models.hotel import Hotel
from backend.app.security.password import hash_password
from backend.app.security.permissions import Permission, has_permission

client = TestClient(app)


def _make_user(db_session, *, username, role, hotel_id=None, password="ValidPass123!"):
    u = User(
        username=username,
        email=f"{username}@example.com",
        hashed_password=hash_password(password),
        full_name=username.title(),
        role=role,
        hotel_id=hotel_id,
        is_active=True,
    )
    db_session.add(u)
    db_session.commit()
    db_session.refresh(u)
    return u


def _make_hotel(db_session, *, code):
    h = Hotel(
        name=code, code=code, is_active=True,
        timezone="UTC", currency="USD",
    )
    db_session.add(h)
    db_session.commit()
    db_session.refresh(h)
    return h


def _login(username, password="ValidPass123!"):
    r = client.post(
        "/api/auth/login",
        json={"username": username, "password": password},
    )
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


# ---------- list_users / get_user isolation ----------

def test_scoped_manager_cannot_see_other_hotel_users(db_session):
    ha = _make_hotel(db_session, code="HA")
    hb = _make_hotel(db_session, code="HB")
    _make_user(db_session, username="mgr_a", role="manager", hotel_id=ha.id)
    _make_user(db_session, username="b_reception", role="reception", hotel_id=hb.id)

    token = _login("mgr_a")
    r = client.get("/api/users", headers=_auth(token))
    assert r.status_code == 200, r.text
    usernames = {u["username"] for u in r.json()["users"]}
    assert "mgr_a" in usernames
    assert "b_reception" not in usernames, "cross-tenant user leaked via list_users"


def test_scoped_manager_cannot_get_other_hotel_user_by_id(db_session):
    ha = _make_hotel(db_session, code="HA")
    hb = _make_hotel(db_session, code="HB")
    _make_user(db_session, username="mgr_a", role="manager", hotel_id=ha.id)
    b_user = _make_user(db_session, username="b_reception", role="reception", hotel_id=hb.id)

    token = _login("mgr_a")
    r = client.get(f"/api/users/{b_user.id}", headers=_auth(token))
    assert r.status_code == 404, f"expected 404 for cross-tenant get, got {r.status_code}"


def test_global_admin_can_see_all_users(db_session):
    ha = _make_hotel(db_session, code="HA")
    _make_user(db_session, username="global_admin", role="admin", hotel_id=None)
    _make_user(db_session, username="scoped_mgr", role="manager", hotel_id=ha.id)

    token = _login("global_admin")
    r = client.get("/api/users", headers=_auth(token))
    assert r.status_code == 200, r.text
    usernames = {u["username"] for u in r.json()["users"]}
    assert "global_admin" in usernames
    assert "scoped_mgr" in usernames


# ---------- create_user hotel_id=None rule ----------

def test_create_non_admin_with_null_hotel_rejected(db_session):
    _make_user(db_session, username="global_admin", role="admin", hotel_id=None)
    token = _login("global_admin")
    payload = {
        "username": "rogue_reception",
        "email": "rogue@example.com",
        "password": "ValidPass123!",
        "role": "reception",
        "hotel_id": None,
    }
    r = client.post("/api/users", json=payload, headers=_auth(token))
    assert r.status_code == 400, r.text
    assert "hotel" in r.json()["detail"].lower()


def test_create_admin_with_null_hotel_allowed(db_session):
    _make_user(db_session, username="global_admin", role="admin", hotel_id=None)
    token = _login("global_admin")
    payload = {
        "username": "second_admin",
        "email": "second_admin@example.com",
        "password": "ValidPass123!",
        "role": "admin",
        "hotel_id": None,
    }
    r = client.post("/api/users", json=payload, headers=_auth(token))
    assert r.status_code == 201, r.text


# ---------- update_user rules ----------

def test_update_non_admin_to_null_hotel_rejected(db_session):
    ha = _make_hotel(db_session, code="HA")
    _make_user(db_session, username="global_admin", role="admin", hotel_id=None)
    target = _make_user(db_session, username="reception_a", role="reception", hotel_id=ha.id)

    token = _login("global_admin")
    r = client.put(
        f"/api/users/{target.id}",
        json={"hotel_id": None},
        headers=_auth(token),
    )
    assert r.status_code == 400, r.text
    assert "hotel" in r.json()["detail"].lower()


def test_scoped_admin_cannot_update_other_hotel_user(db_session):
    ha = _make_hotel(db_session, code="HA")
    hb = _make_hotel(db_session, code="HB")
    _make_user(db_session, username="admin_a", role="admin", hotel_id=ha.id)
    b_user = _make_user(db_session, username="b_mgr", role="manager", hotel_id=hb.id)

    token = _login("admin_a")
    r = client.put(
        f"/api/users/{b_user.id}",
        json={"full_name": "Hijacked"},
        headers=_auth(token),
    )
    assert r.status_code == 404, f"expected 404 for cross-tenant update, got {r.status_code}"


# ---------- deactivate_user scope ----------

def test_scoped_admin_cannot_deactivate_other_hotel_user(db_session):
    ha = _make_hotel(db_session, code="HA")
    hb = _make_hotel(db_session, code="HB")
    _make_user(db_session, username="admin_a", role="admin", hotel_id=ha.id)
    b_user = _make_user(db_session, username="b_mgr", role="manager", hotel_id=hb.id)

    token = _login("admin_a")
    r = client.delete(f"/api/users/{b_user.id}", headers=_auth(token))
    assert r.status_code == 404, f"expected 404 for cross-tenant delete, got {r.status_code}"


# ---------- sanity: permission matrix unchanged ----------

def test_guest_role_lacks_user_view():
    assert not has_permission("guest", Permission.USER_VIEW.value)


def test_housekeeping_role_lacks_user_view():
    assert not has_permission("housekeeping", Permission.USER_VIEW.value)


def test_admin_has_user_view():
    assert has_permission("admin", Permission.USER_VIEW.value)