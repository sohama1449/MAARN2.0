from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, or_, text
from sqlalchemy.orm import Session

from app.core.database import get_db, utcnow
from app.core.deps import require_admin
from app.core.logging_setup import recent_errors
from app.domain.enums import AccountStatus, ListingStatus, Role, VerificationStatus
from app.models import (
    AuditLog,
    BuyerProfile,
    BuyerVerificationRequest,
    Crop,
    KnowledgeDocument,
    MarketplaceListing,
    MarketplaceOrder,
    User,
)
from app.routers.buyer import _request_out
from app.schemas.common import Message
from app.schemas.farm import CropRefIn, CropRefOut
from app.schemas.marketplace import ReviewDecision
from app.services import auth_service
from app.services.audit import audit, notify
from app.services.integrations import integration_status

router = APIRouter(prefix="/admin", tags=["admin"])
Admin = Depends(require_admin)
DB = Depends(get_db)
REVIEWABLE = [VerificationStatus.PENDING, VerificationStatus.UNDER_REVIEW, VerificationStatus.MORE_INFO_REQUIRED]


@router.get("/dashboard", response_model=dict)
def dashboard(_: User = Admin, db: Session = DB):
    users = dict(db.query(User.role, func.count(User.id)).filter(User.status != AccountStatus.DELETED).group_by(User.role).all())
    orders = dict(db.query(MarketplaceOrder.status, func.count(MarketplaceOrder.id)).group_by(MarketplaceOrder.status).all())
    return {
        "users": {"farmers": users.get("farmer", 0), "buyers": users.get("buyer", 0), "admins": users.get("admin", 0)},
        "pending_verifications": db.query(BuyerVerificationRequest).filter(BuyerVerificationRequest.status.in_(REVIEWABLE)).count(),
        "active_listings": db.query(MarketplaceListing).filter_by(status=ListingStatus.ACTIVE).count(),
        "orders_by_status": orders,
        "knowledge_documents": db.query(KnowledgeDocument).filter_by(status="ready").count(),
        "reference_crops": db.query(Crop).count(),
    }


@router.get("/system-health", response_model=dict)
def system_health(live: bool = False, _: User = Admin, db: Session = DB):
    try:
        db.execute(text("SELECT 1"))
        database = {"status": "ok", "dialect": db.bind.dialect.name}
    except Exception as exc:  # pragma: no cover
        database = {"status": "error", "error": exc.__class__.__name__}
    return {"database": database, "integrations": integration_status(check_live=live), "recent_errors": recent_errors()[:50]}


# ── Users ────────────────────────────────────────────────────────────────
@router.get("/users", response_model=dict)
def list_users(role: str | None = None, q: str | None = Query(default=None, max_length=100),
               page: int = Query(default=1, ge=1), page_size: int = Query(default=25, ge=1, le=100),
               _: User = Admin, db: Session = DB):
    query = db.query(User)
    if role:
        query = query.filter(User.role == role)
    if q:
        like = f"%{q.lower()}%"
        query = query.filter(or_(func.lower(User.email).like(like), func.lower(User.full_name).like(like)))
    total = query.count()
    rows = query.order_by(User.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "total": total,
        "items": [
            {"id": u.id, "email": u.email, "full_name": u.full_name, "role": u.role, "status": u.status,
             "email_verified": u.email_verified, "created_at": u.created_at, "last_login_at": u.last_login_at}
            for u in rows
        ],
    }


@router.post("/users/{user_id}/suspend", response_model=Message)
def suspend_user(user_id: int, body: ReviewDecision, request: Request, admin: User = Admin, db: Session = DB):
    u = db.get(User, user_id)
    if u is None or u.role == Role.ADMIN or u.status == AccountStatus.DELETED:
        raise HTTPException(status_code=404, detail="User not found")
    u.status = AccountStatus.SUSPENDED
    auth_service.revoke_all_sessions(db, u)
    audit(db, "admin.user_suspend", admin.id, "user", u.id, request, {"reason": body.reason})
    db.commit()
    return Message(message="User suspended")


@router.post("/users/{user_id}/reactivate", response_model=Message)
def reactivate_user(user_id: int, request: Request, admin: User = Admin, db: Session = DB):
    u = db.get(User, user_id)
    if u is None or u.status != AccountStatus.SUSPENDED:
        raise HTTPException(status_code=404, detail="Suspended user not found")
    u.status = AccountStatus.ACTIVE
    audit(db, "admin.user_reactivate", admin.id, "user", u.id, request)
    db.commit()
    return Message(message="User reactivated")


# ── Buyer verification ───────────────────────────────────────────────────
@router.get("/buyers/pending", response_model=list[dict])
def pending_buyers(_: User = Admin, db: Session = DB):
    reqs = (db.query(BuyerVerificationRequest).filter(BuyerVerificationRequest.status.in_(REVIEWABLE))
            .order_by(BuyerVerificationRequest.created_at).all())
    out = []
    for r in reqs:
        bp = db.get(BuyerProfile, r.buyer_profile_id)
        u = db.get(User, bp.user_id) if bp else None
        out.append({
            **_request_out(db, r),
            "buyer": {
                "user_id": u.id if u else None, "email": u.email if u else None, "mobile": u.mobile if u else None,
                "business_name": bp.business_name if bp else None, "business_type": bp.business_type if bp else None,
                "business_location": bp.business_location if bp else None, "email_verified": u.email_verified if u else None,
            },
        })
    return out


def _decide(db: Session, request_id: int, status: str, admin: User, reason: str | None, request: Request) -> dict:
    r = db.get(BuyerVerificationRequest, request_id)
    if r is None:
        raise HTTPException(status_code=404, detail="Verification request not found")
    if r.status not in REVIEWABLE:
        raise HTTPException(status_code=409, detail=f"This request is already {r.status}.")
    if status in {VerificationStatus.REJECTED, VerificationStatus.MORE_INFO_REQUIRED} and not reason:
        raise HTTPException(status_code=422, detail="A reason is required.")
    bp = db.get(BuyerProfile, r.buyer_profile_id)
    r.status = status
    r.reviewer_id = admin.id
    r.reviewed_at = utcnow()
    r.review_reason = reason
    bp.verification_status = status
    if status == VerificationStatus.APPROVED:
        bp.verified_at = utcnow()
    buyer = db.get(User, bp.user_id)
    labels = {
        VerificationStatus.APPROVED: "Your business has been verified. You can now send enquiries and place orders.",
        VerificationStatus.REJECTED: f"Your verification was rejected: {reason}",
        VerificationStatus.MORE_INFO_REQUIRED: f"More information is required: {reason}",
        VerificationStatus.UNDER_REVIEW: "Your verification request is under review.",
    }
    notify(db, buyer, "verification", "Buyer verification update", labels[status], "/buyer/verification",
           email_pref="email_marketplace")
    audit(db, f"admin.verification_{status}", admin.id, "verification_request", r.id, request, {"reason": reason})
    db.commit()
    return _request_out(db, r)


@router.post("/buyers/{request_id}/start-review", response_model=dict)
def start_review(request_id: int, request: Request, admin: User = Admin, db: Session = DB):
    return _decide(db, request_id, VerificationStatus.UNDER_REVIEW, admin, None, request)


@router.post("/buyers/{request_id}/approve", response_model=dict)
def approve(request_id: int, body: ReviewDecision, request: Request, admin: User = Admin, db: Session = DB):
    return _decide(db, request_id, VerificationStatus.APPROVED, admin, body.reason, request)


@router.post("/buyers/{request_id}/reject", response_model=dict)
def reject(request_id: int, body: ReviewDecision, request: Request, admin: User = Admin, db: Session = DB):
    return _decide(db, request_id, VerificationStatus.REJECTED, admin, body.reason, request)


@router.post("/buyers/{request_id}/request-info", response_model=dict)
def request_info(request_id: int, body: ReviewDecision, request: Request, admin: User = Admin, db: Session = DB):
    return _decide(db, request_id, VerificationStatus.MORE_INFO_REQUIRED, admin, body.reason, request)


# ── Marketplace moderation ───────────────────────────────────────────────
@router.get("/listings", response_model=list[dict])
def all_listings(status: str | None = None, _: User = Admin, db: Session = DB):
    q = db.query(MarketplaceListing)
    if status:
        q = q.filter(MarketplaceListing.status == status)
    return [
        {"id": l.id, "title": l.title, "commodity": l.commodity, "farmer_id": l.farmer_id, "status": l.status,
         "district": l.district, "quantity_total": l.quantity_total, "unit": l.unit, "expected_price": l.expected_price,
         "price_unit": l.price_unit, "created_at": l.created_at, "moderation_reason": l.moderation_reason}
        for l in q.order_by(MarketplaceListing.created_at.desc()).limit(500).all()
    ]


@router.post("/listings/{listing_id}/remove", response_model=Message)
def remove_listing(listing_id: int, body: ReviewDecision, request: Request, admin: User = Admin, db: Session = DB):
    l = db.get(MarketplaceListing, listing_id)
    if l is None:
        raise HTTPException(status_code=404, detail="Listing not found")
    if not body.reason:
        raise HTTPException(status_code=422, detail="A reason is required.")
    l.status = ListingStatus.REMOVED_BY_MODERATOR
    l.moderation_reason = body.reason
    notify(db, db.get(User, l.farmer_id), "marketplace", "Listing removed by moderator", body.reason, "/farmer/mandi")
    audit(db, "admin.listing_remove", admin.id, "listing", l.id, request, {"reason": body.reason})
    db.commit()
    return Message(message="Listing removed")


# ── Reference crops ──────────────────────────────────────────────────────
@router.get("/crops", response_model=list[CropRefOut])
def admin_crops(_: User = Admin, db: Session = DB):
    return db.query(Crop).order_by(Crop.name).all()


@router.post("/crops", response_model=CropRefOut, status_code=201)
def create_crop(body: CropRefIn, request: Request, admin: User = Admin, db: Session = DB):
    if db.query(Crop).filter(func.lower(Crop.name) == body.name.lower()).first():
        raise HTTPException(status_code=409, detail="A crop with this name already exists")
    c = Crop(**body.model_dump())
    db.add(c)
    db.flush()
    audit(db, "admin.crop_create", admin.id, "crop", c.id, request)
    db.commit()
    db.refresh(c)
    return c


@router.put("/crops/{crop_id}", response_model=CropRefOut)
def update_crop(crop_id: int, body: CropRefIn, request: Request, admin: User = Admin, db: Session = DB):
    c = db.get(Crop, crop_id)
    if c is None:
        raise HTTPException(status_code=404, detail="Crop not found")
    for k, v in body.model_dump().items():
        setattr(c, k, v)
    audit(db, "admin.crop_update", admin.id, "crop", c.id, request)
    db.commit()
    db.refresh(c)
    return c


@router.post("/crops/{crop_id}/toggle", response_model=CropRefOut)
def toggle_crop(crop_id: int, admin: User = Admin, db: Session = DB):
    c = db.get(Crop, crop_id)
    if c is None:
        raise HTTPException(status_code=404, detail="Crop not found")
    c.is_active = not c.is_active
    db.commit()
    db.refresh(c)
    return c


# ── Audit ────────────────────────────────────────────────────────────────
@router.get("/audit-logs", response_model=list[dict])
def audit_logs(action: str | None = None, actor_id: int | None = None, limit: int = Query(default=100, le=500),
               _: User = Admin, db: Session = DB):
    q = db.query(AuditLog)
    if action:
        q = q.filter(AuditLog.action.like(f"{action}%"))
    if actor_id:
        q = q.filter(AuditLog.actor_id == actor_id)
    return [
        {"id": a.id, "time": a.created_at, "actor_id": a.actor_id, "action": a.action, "entity_type": a.entity_type,
         "entity_id": a.entity_id, "ip_address": a.ip_address, "details": a.details}
        for a in q.order_by(AuditLog.id.desc()).limit(limit).all()
    ]
