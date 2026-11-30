from __future__ import annotations

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("sqlalchemy")

from tests.conftest import STRONG, buyer_payload, csrf, farmer_payload, latest_token, make_admin, register_verify_login


def test_no_users_exist_on_fresh_install(app_client):
    from app.core.database import SessionLocal
    from app.models import Farm, MarketplaceListing, User

    db = SessionLocal()
    try:
        assert db.query(User).count() == 0
        assert db.query(Farm).count() == 0
        assert db.query(MarketplaceListing).count() == 0
    finally:
        db.close()


def test_farmer_registration_hashes_password_and_requires_verification(app_client):
    r = app_client.post("/api/auth/register/farmer", json=farmer_payload())
    assert r.status_code == 201
    assert r.json()["email_sent"] is True
    from app.core.database import SessionLocal
    from app.models import User

    db = SessionLocal()
    u = db.query(User).filter_by(email="farmer.one@example.org").one()
    assert u.password_hash.startswith("$argon2id$") and STRONG not in u.password_hash
    db.close()
    r = app_client.post("/api/auth/login", json={"identifier": "farmer.one@example.org", "password": STRONG})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "email_not_verified"


def test_buyer_registration_and_duplicate_email(app_client):
    assert app_client.post("/api/auth/register/buyer", json=buyer_payload()).status_code == 201
    r = app_client.post("/api/auth/register/buyer", json=buyer_payload())
    assert r.status_code == 409
    r = app_client.post("/api/auth/register/farmer", json=farmer_payload(email="buyer.one@example.org"))
    assert r.status_code == 409


def test_registration_validation(app_client):
    bad = farmer_payload(password="weakpass", confirm_password="weakpass")
    assert app_client.post("/api/auth/register/farmer", json=bad).status_code == 422
    bad = farmer_payload(accept_terms=False)
    assert app_client.post("/api/auth/register/farmer", json=bad).status_code == 422
    bad = buyer_payload(gstin="27AAPFU0939F1ZX")
    assert app_client.post("/api/auth/register/buyer", json=bad).status_code == 422


def test_login_logout_and_me(app_client):
    user = register_verify_login(app_client, "farmer", farmer_payload())
    assert user["role"] == "farmer" and user["email_verified"] is True
    assert app_client.get("/api/auth/me").status_code == 200
    assert app_client.post("/api/auth/logout").status_code == 200
    assert app_client.get("/api/auth/me").status_code == 401


def test_invalid_login_and_progressive_lockout(app_client):
    register_verify_login(app_client, "farmer", farmer_payload())
    app_client.post("/api/auth/logout")
    for _ in range(5):
        r = app_client.post("/api/auth/login", json={"identifier": "farmer.one@example.org", "password": "Wrong#Pass1234"})
        assert r.status_code == 401
    r = app_client.post("/api/auth/login", json={"identifier": "farmer.one@example.org", "password": STRONG})
    assert r.status_code == 429
    assert app_client.post("/api/auth/login", json={"identifier": "nobody@example.org", "password": STRONG}).status_code == 401


def test_password_reset_single_use_and_session_invalidation(app_client, new_client):
    register_verify_login(app_client, "farmer", farmer_payload())
    other = new_client()
    r = other.post("/api/auth/forgot-password", json={"email": "farmer.one@example.org"})
    assert r.status_code == 200
    unknown = other.post("/api/auth/forgot-password", json={"email": "unknown@example.org"})
    assert unknown.json() == r.json()  # no account enumeration
    token = latest_token("farmer.one@example.org", "reset")
    new_pw = "N3w!Harvest#2027"
    assert other.post("/api/auth/reset-password", json={"token": token, "password": new_pw, "confirm_password": new_pw}).status_code == 200
    assert other.post("/api/auth/reset-password", json={"token": token, "password": new_pw, "confirm_password": new_pw}).status_code == 400
    # Existing session was invalidated by the reset
    assert app_client.get("/api/auth/me").status_code == 401
    assert other.post("/api/auth/login", json={"identifier": "farmer.one@example.org", "password": new_pw}).status_code == 200


def test_refresh_rotation_and_reuse_detection(app_client, new_client):
    register_verify_login(app_client, "farmer", farmer_payload(), remember=True)
    old_refresh = app_client.cookies.get("agrimind_refresh")
    r = app_client.post("/api/auth/refresh", headers=csrf(app_client))
    assert r.status_code == 200
    new_refresh = app_client.cookies.get("agrimind_refresh")
    assert new_refresh != old_refresh
    # An attacker re-using the rotated token: the whole token family is revoked.
    attacker = new_client()
    token = "x" * 40
    r = attacker.post("/api/auth/refresh", headers={
        "Cookie": f"agrimind_refresh={old_refresh}; agrimind_csrf={token}", "X-CSRF-Token": token})
    assert r.status_code == 401
    # ...including the legitimate client's newest token.
    r = attacker.post("/api/auth/refresh", headers={
        "Cookie": f"agrimind_refresh={new_refresh}; agrimind_csrf={token}", "X-CSRF-Token": token})
    assert r.status_code == 401


def test_csrf_required_for_cookie_authenticated_mutations(app_client):
    register_verify_login(app_client, "farmer", farmer_payload())
    r = app_client.post("/api/farms", json={"name": "A", "state": "MH", "district": "Pune", "village": "X", "area": 1, "area_unit": "acre"})
    assert r.status_code == 403


def test_expired_token_rejected(app_client):
    import jwt
    from datetime import datetime, timedelta, timezone

    from app.core.config import get_settings

    user = register_verify_login(app_client, "farmer", farmer_payload())
    s = get_settings()
    expired = jwt.encode({"sub": str(user["id"]), "role": "farmer", "tv": 0, "type": "access",
                          "exp": int((datetime.now(timezone.utc) - timedelta(minutes=1)).timestamp())},
                         s.JWT_SECRET_KEY, algorithm=s.JWT_ALGORITHM)
    app_client.cookies.clear()
    assert app_client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401


def test_role_enforcement(app_client, new_client):
    register_verify_login(app_client, "farmer", farmer_payload())
    assert app_client.get("/api/buyer/profile").status_code == 403
    assert app_client.get("/api/admin/dashboard").status_code == 403
    b = new_client()
    register_verify_login(b, "buyer", buyer_payload())
    assert b.get("/api/farms").status_code == 403
    assert b.get("/api/admin/users").status_code == 403
    a = new_client()
    make_admin(a)
    assert a.get("/api/admin/dashboard").status_code == 200
    assert a.get("/api/farms").status_code == 403


def test_profile_update_change_password_and_delete(app_client):
    register_verify_login(app_client, "farmer", farmer_payload())
    r = app_client.put("/api/profile", json={"preferred_language": "hi", "notification_preferences": {"email_reminders": False}},
                       headers=csrf(app_client))
    assert r.status_code == 200 and r.json()["preferred_language"] == "hi"
    new_pw = "An0ther!Strong#Pw"
    r = app_client.put("/api/profile/password", json={"current_password": STRONG, "password": new_pw, "confirm_password": new_pw},
                       headers=csrf(app_client))
    assert r.status_code == 200
    assert app_client.get("/api/auth/me").status_code == 200  # this device stays signed in
    r = app_client.request("DELETE", "/api/profile", json={"password": new_pw, "confirm": "DELETE"}, headers=csrf(app_client))
    assert r.status_code == 200
    assert app_client.post("/api/auth/login", json={"identifier": "farmer.one@example.org", "password": new_pw}).status_code == 401
