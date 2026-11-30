from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.core.database import get_db, utcnow
from app.core.deps import get_current_user
from app.core.security import hash_password, verify_password
from app.domain.enums import AccountStatus, ListingStatus, Role
from app.models import FarmerProfile, MarketplaceListing, MarketplaceOrder, User
from app.schemas.auth import ChangePassword, DeleteAccount, ProfileUpdate, UserOut
from app.schemas.common import Message
from app.services import auth_service
from app.services.audit import audit

router = APIRouter(prefix="/profile", tags=["profile"])

OPEN_ORDER_STATES = {"pending_confirmation", "confirmed", "preparing", "dispatched", "delivered", "disputed"}


@router.get("", response_model=UserOut)
def get_profile(user: User = Depends(get_current_user)):
    return user


@router.put("", response_model=UserOut)
def update_profile(body: ProfileUpdate, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = body.model_dump(exclude_unset=True)
    for field in ("full_name", "preferred_language"):
        if field in data and data[field] is not None:
            setattr(user, field, data[field])
    if data.get("mobile") and data["mobile"] != user.mobile:
        user.mobile = data["mobile"]
        user.mobile_verified = False  # a changed number must be re-verified before mobile login
    if data.get("notification_preferences") is not None:
        user.notification_preferences = {**(user.notification_preferences or {}), **data["notification_preferences"]}
    if user.role == Role.FARMER:
        fp = db.query(FarmerProfile).filter_by(user_id=user.id).first()
        if fp:
            for field in ("state", "district", "village", "farming_experience_years", "main_crops", "onboarding_completed"):
                if field in data and data[field] is not None:
                    setattr(fp, field, data[field])
    audit(db, "profile.update", user.id, "user", user.id, request, {"fields": sorted(data)})
    db.commit()
    db.refresh(user)
    return user


@router.put("/password", response_model=Message)
def change_password(body: ChangePassword, request: Request, response: Response,
                    user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    user.password_hash = hash_password(body.password)
    user.password_changed_at = utcnow()
    auth_service.revoke_all_sessions(db, user)
    auth_service.issue_session(db, response, user, False, request)  # keep this device signed in
    audit(db, "profile.password_changed", user.id, "user", user.id, request)
    db.commit()
    return Message(message="Password changed. Other devices have been signed out.")


@router.delete("", response_model=Message)
def delete_account(body: DeleteAccount, request: Request, response: Response,
                   user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Account deletion: personal data is anonymised immediately; transactional records
    (orders, sales) are retained in anonymised form for the counterparty's history."""
    if not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=400, detail="Password is incorrect")
    open_orders = db.query(MarketplaceOrder).filter(
        ((MarketplaceOrder.buyer_id == user.id) | (MarketplaceOrder.farmer_id == user.id)),
        MarketplaceOrder.status.in_(OPEN_ORDER_STATES),
    ).count()
    if open_orders:
        raise HTTPException(status_code=409, detail="Complete or cancel your open orders before deleting your account.")
    if user.role == Role.ADMIN:
        raise HTTPException(status_code=409, detail="Administrator accounts are removed through the provisioning CLI.")
    db.query(MarketplaceListing).filter(MarketplaceListing.farmer_id == user.id).update(
        {MarketplaceListing.status: ListingStatus.DEACTIVATED}, synchronize_session=False
    )
    now = utcnow()
    user.deletion_requested_at = now
    user.deleted_at = now
    user.status = AccountStatus.DELETED
    user.email = f"deleted-{user.id}-{int(now.timestamp())}@deleted.invalid"
    user.mobile = "0000000000"
    user.full_name = "Deleted user"
    user.password_hash = "!"
    auth_service.revoke_all_sessions(db, user)
    if user.buyer_profile:
        bp = user.buyer_profile
        bp.business_name = "Deleted buyer"
        bp.contact_person = "Deleted user"
        bp.business_address = None
        bp.gstin = None
        bp.business_registration_number = None
    audit(db, "profile.deleted", user.id, "user", user.id, request)
    db.commit()
    auth_service.clear_auth_cookies(response)
    return Message(message="Your account has been deleted.")
