"""Session issuing, refresh-token rotation, one-time tokens and login throttling."""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import aware, utcnow
from app.core.security import (
    ACCESS_COOKIE,
    CSRF_COOKIE,
    REFRESH_COOKIE,
    create_access_token,
    hash_token,
    new_opaque_token,
)
from app.models import RefreshToken, User, UserToken

REFRESH_PATH = "/api/auth"


def _cookie_kwargs() -> dict:
    s = get_settings()
    return {"secure": s.cookie_secure, "samesite": s.COOKIE_SAMESITE, "domain": s.COOKIE_DOMAIN}


def set_auth_cookies(response: Response, access: str, refresh: str, refresh_max_age: int | None) -> str:
    s = get_settings()
    kw = _cookie_kwargs()
    response.set_cookie(
        ACCESS_COOKIE, access, httponly=True, max_age=s.ACCESS_TOKEN_EXPIRE_MINUTES * 60, path="/", **kw
    )
    # refresh_max_age None -> session cookie (browser discards it on close) when "remember me" is off
    response.set_cookie(REFRESH_COOKIE, refresh, httponly=True, max_age=refresh_max_age, path=REFRESH_PATH, **kw)
    csrf = secrets.token_urlsafe(32)
    response.set_cookie(CSRF_COOKIE, csrf, httponly=False, max_age=refresh_max_age, path="/", **kw)
    return csrf


def clear_auth_cookies(response: Response) -> None:
    kw = _cookie_kwargs()
    response.delete_cookie(ACCESS_COOKIE, path="/", **kw)
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_PATH, **kw)
    response.delete_cookie(CSRF_COOKIE, path="/", **kw)


def issue_session(
    db: Session, response: Response, user: User, remember_me: bool, request: Request | None, family_id: str | None = None
) -> dict:
    s = get_settings()
    days = s.REMEMBER_ME_REFRESH_DAYS if remember_me else s.REFRESH_TOKEN_EXPIRE_DAYS
    raw_refresh = new_opaque_token()
    rt = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(raw_refresh),
        family_id=family_id or secrets.token_hex(16),
        expires_at=utcnow() + timedelta(days=days),
        remember_me=remember_me,
        user_agent=(request.headers.get("user-agent", "")[:255] if request else None),
        ip_address=(request.client.host if request and request.client else None),
    )
    db.add(rt)
    db.flush()
    access, exp = create_access_token(user.id, user.role, user.token_version)
    csrf = set_auth_cookies(response, access, raw_refresh, days * 86400 if remember_me else None)
    return {"refresh_token_row": rt, "access_expires_at": exp, "csrf_token": csrf}


def rotate_refresh(db: Session, response: Response, raw_refresh: str | None, request: Request) -> tuple[User, dict]:
    invalid = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired. Please log in again.")
    if not raw_refresh:
        raise invalid
    row = db.query(RefreshToken).filter_by(token_hash=hash_token(raw_refresh)).first()
    if row is None:
        raise invalid
    now = utcnow()
    if row.revoked_at is not None:
        # Re-use of a rotated/revoked token: assume theft and revoke the whole family.
        db.query(RefreshToken).filter(
            RefreshToken.family_id == row.family_id, RefreshToken.revoked_at.is_(None)
        ).update({RefreshToken.revoked_at: now}, synchronize_session=False)
        db.commit()
        clear_auth_cookies(response)
        raise invalid
    if aware(row.expires_at) <= now:
        raise invalid
    user = db.get(User, row.user_id)
    if user is None or user.status != "active":
        raise invalid
    row.revoked_at = now
    session = issue_session(db, response, user, row.remember_me, request, family_id=row.family_id)
    row.replaced_by_id = session["refresh_token_row"].id
    return user, session


def revoke_refresh(db: Session, raw_refresh: str | None) -> None:
    if not raw_refresh:
        return
    row = db.query(RefreshToken).filter_by(token_hash=hash_token(raw_refresh)).first()
    if row and row.revoked_at is None:
        row.revoked_at = utcnow()


def revoke_all_sessions(db: Session, user: User) -> None:
    user.token_version += 1
    db.query(RefreshToken).filter(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None)).update(
        {RefreshToken.revoked_at: utcnow()}, synchronize_session=False
    )


# ── One-time tokens ──────────────────────────────────────────────────────
def create_user_token(db: Session, user: User, purpose: str, lifetime: timedelta) -> str:
    # Invalidate earlier unused tokens of the same purpose.
    db.query(UserToken).filter(
        UserToken.user_id == user.id, UserToken.purpose == purpose, UserToken.used_at.is_(None)
    ).update({UserToken.used_at: utcnow()}, synchronize_session=False)
    raw = new_opaque_token()
    db.add(UserToken(user_id=user.id, purpose=purpose, token_hash=hash_token(raw), expires_at=utcnow() + lifetime))
    return raw


def consume_user_token(db: Session, raw: str, purpose: str) -> User:
    bad = HTTPException(status_code=400, detail="This link is invalid or has expired. Please request a new one.")
    row = db.query(UserToken).filter_by(token_hash=hash_token(raw), purpose=purpose).first()
    if row is None or row.used_at is not None or aware(row.expires_at) <= utcnow():
        raise bad
    user = db.get(User, row.user_id)
    if user is None or user.status != "active":
        raise bad
    row.used_at = utcnow()
    return user


# ── Login throttling ─────────────────────────────────────────────────────
def check_lock(user: User) -> None:
    locked = aware(user.locked_until)
    if locked and locked > utcnow():
        minutes = max(1, int((locked - utcnow()).total_seconds() // 60) + 1)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed attempts. Try again in about {minutes} minute(s) or reset your password.",
        )


def register_failure(user: User) -> None:
    s = get_settings()
    user.failed_login_count += 1
    if user.failed_login_count >= s.LOGIN_MAX_ATTEMPTS:
        # Progressive lockout: doubles with each further block of failures, capped at 24h.
        level = user.failed_login_count // s.LOGIN_MAX_ATTEMPTS
        minutes = min(s.LOGIN_LOCKOUT_MINUTES * (2 ** (level - 1)), 24 * 60)
        user.locked_until = datetime.now(timezone.utc) + timedelta(minutes=minutes)


def register_success(user: User) -> None:
    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = utcnow()
