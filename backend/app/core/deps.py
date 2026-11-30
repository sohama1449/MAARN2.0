"""Authentication / authorisation dependencies and ownership helpers."""
from __future__ import annotations

from typing import Type, TypeVar

import jwt
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import ACCESS_COOKIE, decode_access_token
from app.domain.enums import AccountStatus, Role, VerificationStatus
from app.models import BuyerProfile, User

T = TypeVar("T")

UNAUTHENTICATED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Authentication required",
    headers={"WWW-Authenticate": "Bearer"},
)


def _token_from_request(request: Request) -> str | None:
    token = request.cookies.get(ACCESS_COOKIE)
    if token:
        return token
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return None


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = _token_from_request(request)
    if not token:
        raise UNAUTHENTICATED
    try:
        payload = decode_access_token(token)
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise UNAUTHENTICATED
    user = db.get(User, user_id)
    if user is None or user.status != AccountStatus.ACTIVE or payload.get("tv") != user.token_version:
        raise UNAUTHENTICATED
    request.state.user_id = user.id
    return user


def require_roles(*roles: str):
    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not have access to this area")
        return user

    return dependency


require_farmer = require_roles(Role.FARMER)
require_buyer = require_roles(Role.BUYER)
require_admin = require_roles(Role.ADMIN)


def get_buyer_profile(db: Session, user: User) -> BuyerProfile:
    profile = db.query(BuyerProfile).filter_by(user_id=user.id).first()
    if profile is None:
        raise HTTPException(status_code=404, detail="Buyer profile not found")
    return profile


def require_verified_buyer(user: User = Depends(require_buyer), db: Session = Depends(get_db)) -> User:
    profile = get_buyer_profile(db, user)
    if profile.verification_status != VerificationStatus.APPROVED:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your buyer account must be verified by AgriMind AI before you can perform this action.",
        )
    return user


def get_owned(db: Session, model: Type[T], obj_id: int, owner_id: int, owner_field: str = "owner_id") -> T:
    """Fetch a row that belongs to ``owner_id``. Returns 404 (not 403) for other users'
    rows so that the existence of foreign records is not disclosed."""
    obj = db.query(model).filter(getattr(model, "id") == obj_id, getattr(model, owner_field) == owner_id).first()
    if obj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{model.__name__} not found")
    return obj
