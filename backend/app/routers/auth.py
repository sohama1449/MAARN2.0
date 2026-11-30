from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db, utcnow
from app.core.deps import get_current_user
from app.core.rate_limit import rate_limit
from app.core.security import REFRESH_COOKIE, hash_password, needs_rehash, verify_password
from app.domain.enums import Role, TokenPurpose, VerificationStatus
from app.domain.validators import normalize_mobile
from app.models import BuyerProfile, FarmerProfile, User
from app.schemas.auth import (
    AuthResponse,
    BuyerRegister,
    EmailOnly,
    FarmerRegister,
    LoginRequest,
    RegisterResponse,
    ResetPassword,
    TokenOnly,
    UserOut,
)
from app.schemas.common import Message
from app.services import auth_service
from app.services.audit import audit
from app.services.email_service import (
    EmailDeliveryError,
    EmailNotConfigured,
    send_password_reset_email,
    send_verification_email,
)

router = APIRouter(prefix="/auth", tags=["auth"])

GENERIC_EMAIL_RESPONSE = "If an account exists for that email, a message has been sent."


def _send_verification(db: Session, user: User) -> bool:
    token = auth_service.create_user_token(
        db, user, TokenPurpose.EMAIL_VERIFICATION, timedelta(hours=get_settings().EMAIL_VERIFICATION_TOKEN_HOURS)
    )
    db.commit()
    try:
        send_verification_email(user.email, user.full_name, token)
        return True
    except (EmailNotConfigured, EmailDeliveryError):
        return False


def _email_taken(db: Session, email: str) -> None:
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")


def _register_message(sent: bool) -> str:
    if sent:
        return "Account created. Check your email to verify your address."
    return (
        "Account created, but the verification email could not be sent because email delivery is not "
        "configured or failed. Ask the administrator to configure SMTP, then use 'Resend verification'."
    )


@router.post("/register/farmer", response_model=RegisterResponse, status_code=201,
             dependencies=[Depends(rate_limit("register", 10, 3600))])
def register_farmer(body: FarmerRegister, request: Request, db: Session = Depends(get_db)):
    _email_taken(db, body.email)
    user = User(
        email=body.email,
        mobile=body.mobile,
        password_hash=hash_password(body.password),
        role=Role.FARMER,
        full_name=body.full_name,
        preferred_language=body.preferred_language,
        terms_accepted_at=utcnow(),
    )
    db.add(user)
    db.flush()
    db.add(
        FarmerProfile(
            user_id=user.id,
            state=body.state,
            district=body.district,
            village=body.village,
            farming_experience_years=body.farming_experience_years,
            main_crops=body.main_crops,
            initial_farm_name=body.farm_name,
            initial_farm_area=body.farm_area,
            initial_farm_area_unit=body.farm_area_unit,
        )
    )
    audit(db, "user.register", user.id, "user", user.id, request, {"role": "farmer"})
    db.commit()
    sent = _send_verification(db, user)
    return RegisterResponse(message=_register_message(sent), email_sent=sent, user_id=user.id)


@router.post("/register/buyer", response_model=RegisterResponse, status_code=201,
             dependencies=[Depends(rate_limit("register", 10, 3600))])
def register_buyer(body: BuyerRegister, request: Request, db: Session = Depends(get_db)):
    _email_taken(db, body.email)
    user = User(
        email=body.email,
        mobile=body.mobile,
        password_hash=hash_password(body.password),
        role=Role.BUYER,
        full_name=body.contact_person,
        preferred_language=body.preferred_language,
        terms_accepted_at=utcnow(),
    )
    db.add(user)
    db.flush()
    db.add(
        BuyerProfile(
            user_id=user.id,
            business_name=body.business_name,
            contact_person=body.contact_person,
            business_type=body.business_type,
            business_location=body.business_location,
            state=body.state,
            district=body.district,
            business_address=body.business_address,
            gstin=body.gstin,
            business_registration_number=body.business_registration_number,
            preferred_commodities=body.preferred_commodities,
            verification_status=VerificationStatus.NOT_SUBMITTED,
        )
    )
    audit(db, "user.register", user.id, "user", user.id, request, {"role": "buyer"})
    db.commit()
    sent = _send_verification(db, user)
    return RegisterResponse(message=_register_message(sent), email_sent=sent, user_id=user.id)


def _find_login_user(db: Session, identifier: str) -> User | None:
    ident = identifier.strip()
    if "@" in ident:
        return db.query(User).filter(User.email == ident.lower()).first()
    try:
        mobile = normalize_mobile(ident)
    except ValueError:
        return None
    matches = db.query(User).filter(User.mobile == mobile, User.mobile_verified.is_(True)).all()
    return matches[0] if len(matches) == 1 else None


@router.post("/login", response_model=AuthResponse, dependencies=[Depends(rate_limit("login", 20, 300))])
def login(body: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    user = _find_login_user(db, body.identifier)
    invalid = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email/mobile or password.")
    if user is None:
        verify_password(body.password, None)  # constant-time-ish: always run a hash verification
        raise invalid
    auth_service.check_lock(user)
    if not verify_password(body.password, user.password_hash):
        auth_service.register_failure(user)
        audit(db, "auth.login_failed", user.id, "user", user.id, request)
        db.commit()
        raise invalid
    if user.status != "active":
        raise HTTPException(status_code=403, detail="This account is not active. Contact support.")
    if get_settings().REQUIRE_EMAIL_VERIFICATION_FOR_LOGIN and not user.email_verified:
        raise HTTPException(
            status_code=403,
            detail={"code": "email_not_verified", "message": "Please verify your email address before logging in."},
        )
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    auth_service.register_success(user)
    session = auth_service.issue_session(db, response, user, body.remember_me, request)
    audit(db, "auth.login", user.id, "user", user.id, request)
    db.commit()
    db.refresh(user)
    return AuthResponse(
        user=UserOut.model_validate(user),
        access_token_expires_at=session["access_expires_at"],
        csrf_token=session["csrf_token"],
    )


@router.post("/refresh", response_model=AuthResponse, dependencies=[Depends(rate_limit("refresh", 60, 300))])
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    user, session = auth_service.rotate_refresh(db, response, request.cookies.get(REFRESH_COOKIE), request)
    db.commit()
    return AuthResponse(
        user=UserOut.model_validate(user),
        access_token_expires_at=session["access_expires_at"],
        csrf_token=session["csrf_token"],
    )


@router.post("/logout", response_model=Message)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    auth_service.revoke_refresh(db, request.cookies.get(REFRESH_COOKIE))
    db.commit()
    auth_service.clear_auth_cookies(response)
    return Message(message="Logged out")


@router.post("/logout-all", response_model=Message)
def logout_all(request: Request, response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    auth_service.revoke_all_sessions(db, user)
    audit(db, "auth.logout_all", user.id, "user", user.id, request)
    db.commit()
    auth_service.clear_auth_cookies(response)
    return Message(message="Signed out of all devices")


@router.post("/verify-email", response_model=Message, dependencies=[Depends(rate_limit("verify", 30, 600))])
def verify_email(body: TokenOnly, request: Request, db: Session = Depends(get_db)):
    user = auth_service.consume_user_token(db, body.token, TokenPurpose.EMAIL_VERIFICATION)
    if user.email_verified_at is None:
        user.email_verified_at = utcnow()
    audit(db, "auth.email_verified", user.id, "user", user.id, request)
    db.commit()
    return Message(message="Email verified. You can now log in.")


@router.post("/resend-verification", response_model=Message, dependencies=[Depends(rate_limit("resend", 5, 3600))])
def resend_verification(body: EmailOnly, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == body.email.lower()).first()
    if user and user.status == "active" and not user.email_verified:
        _send_verification(db, user)
    return Message(message=GENERIC_EMAIL_RESPONSE)


@router.post("/forgot-password", response_model=Message, dependencies=[Depends(rate_limit("forgot", 5, 3600))])
def forgot_password(body: EmailOnly, request: Request, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == body.email.lower()).first()
    if user and user.status == "active":
        token = auth_service.create_user_token(
            db, user, TokenPurpose.PASSWORD_RESET, timedelta(minutes=get_settings().PASSWORD_RESET_TOKEN_MINUTES)
        )
        audit(db, "auth.password_reset_requested", user.id, "user", user.id, request)
        db.commit()
        try:
            send_password_reset_email(user.email, user.full_name, token)
        except (EmailNotConfigured, EmailDeliveryError):
            pass  # Response is identical either way to avoid account enumeration.
    return Message(message=GENERIC_EMAIL_RESPONSE)


@router.post("/reset-password", response_model=Message, dependencies=[Depends(rate_limit("reset", 10, 3600))])
def reset_password(body: ResetPassword, request: Request, response: Response, db: Session = Depends(get_db)):
    user = auth_service.consume_user_token(db, body.token, TokenPurpose.PASSWORD_RESET)
    user.password_hash = hash_password(body.password)
    user.password_changed_at = utcnow()
    user.failed_login_count = 0
    user.locked_until = None
    # Possession of the reset link proves control of the mailbox.
    if user.email_verified_at is None:
        user.email_verified_at = utcnow()
    auth_service.revoke_all_sessions(db, user)
    audit(db, "auth.password_reset", user.id, "user", user.id, request)
    db.commit()
    auth_service.clear_auth_cookies(response)
    return Message(message="Password updated. Please log in with your new password.")


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.get("/csrf", response_model=dict)
def csrf_token(request: Request):
    """Lets the SPA read the CSRF token after a page reload (cookie is readable anyway)."""
    from app.core.security import CSRF_COOKIE

    return {"csrf_token": request.cookies.get(CSRF_COOKIE)}
