"""Test configuration.

Tests use an isolated temporary SQLite database, upload folder and development
mail folder created for the test session. They never touch the application's real
database. Fixtures create users through the public registration API: these are
temporary test fixtures, not demo data, and are destroyed after each test.
"""
from __future__ import annotations

import os
import re
import shutil
import tempfile
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="agrimind-test-"))
os.environ.update({
    "APP_ENV": "test",
    "DATABASE_URL": f"sqlite:///{(_TMP / 'test.db').as_posix()}",
    "JWT_SECRET_KEY": "test-secret-key-that-is-long-enough-for-hs256-0123456789",
    "EMAIL_BACKEND": "file",
    "DEV_MAIL_DIRECTORY": str(_TMP / "mail"),
    "UPLOAD_DIRECTORY": str(_TMP / "uploads"),
    "RATE_LIMIT_ENABLED": "false",
    "GROQ_API_KEY": "",
    "GROQ_MODEL": "",
    "GROQ_VISION_MODEL": "",
    "DATA_GOV_IN_API_KEY": "",
    "REQUIRE_EMAIL_VERIFICATION_FOR_LOGIN": "true",
})

STRONG = "Kh3t!Secure#2026"


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(_TMP, ignore_errors=True)


@pytest.fixture()
def app_client():
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from app.core.database import Base, engine
    from app.core.rate_limit import limiter
    import app.models  # noqa: F401
    from app.main import app

    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    limiter.reset()
    shutil.rmtree(_TMP / "mail", ignore_errors=True)
    with TestClient(app) as client:
        yield client
    Base.metadata.drop_all(engine)


@pytest.fixture()
def new_client():
    """Factory for additional independent browser sessions (separate cookie jars)."""
    from fastapi.testclient import TestClient
    from app.main import app

    clients = []

    def make():
        c = TestClient(app)
        clients.append(c)
        return c

    yield make
    for c in clients:
        c.close()


def latest_token(email: str, kind: str) -> str:
    """Read the most recent development email sent to ``email`` and extract the token."""
    mail_dir = _TMP / "mail"
    safe = "".join(c if c.isalnum() else "_" for c in email)
    files = sorted(mail_dir.glob(f"*_{safe}.eml"))
    assert files, f"no email for {email}"
    path = "verify-email" if kind == "verify" else "reset-password"
    for f in reversed(files):
        m = re.search(rf"/{path}\?token=([A-Za-z0-9_\-]+)", f.read_text(encoding="utf-8", errors="ignore"))
        if m:
            return m.group(1)
    raise AssertionError(f"no {kind} link found for {email}")


def csrf(client) -> dict:
    return {"X-CSRF-Token": client.cookies.get("agrimind_csrf") or ""}


def farmer_payload(email="farmer.one@example.org", **kw) -> dict:
    data = {
        "full_name": "Sunita Pawar", "email": email, "mobile": "9876543210", "password": STRONG,
        "confirm_password": STRONG, "state": "Maharashtra", "district": "Pune", "village": "Baramati",
        "preferred_language": "mr", "accept_terms": True,
    }
    data.update(kw)
    return data


def buyer_payload(email="buyer.one@example.org", **kw) -> dict:
    data = {
        "business_name": "Sahyadri Traders", "contact_person": "Anil Joshi", "email": email, "mobile": "9123456780",
        "password": STRONG, "confirm_password": STRONG, "business_type": "wholesaler",
        "business_location": "Pune APMC", "preferred_commodities": ["Onion"], "accept_terms": True,
    }
    data.update(kw)
    return data


def register_verify_login(client, role: str, payload: dict, remember: bool = False) -> dict:
    r = client.post(f"/api/auth/register/{role}", json=payload)
    assert r.status_code == 201, r.text
    token = latest_token(payload["email"], "verify")
    assert client.post("/api/auth/verify-email", json={"token": token}).status_code == 200
    r = client.post("/api/auth/login", json={"identifier": payload["email"], "password": payload["password"],
                                             "remember_me": remember})
    assert r.status_code == 200, r.text
    return r.json()["user"]


def make_admin(client, email="admin@example.org") -> dict:
    """Provision an administrator directly in the temporary test DB (mirrors the CLI)."""
    from app.core.database import SessionLocal, utcnow
    from app.core.security import hash_password
    from app.models import User

    db = SessionLocal()
    try:
        db.add(User(email=email, mobile="9000000001", password_hash=hash_password(STRONG), role="admin",
                    full_name="Test Admin", email_verified_at=utcnow(), terms_accepted_at=utcnow()))
        db.commit()
    finally:
        db.close()
    r = client.post("/api/auth/login", json={"identifier": email, "password": STRONG})
    assert r.status_code == 200, r.text
    return r.json()["user"]
