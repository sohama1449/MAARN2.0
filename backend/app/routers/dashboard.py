from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db, utcnow
from app.core.deps import get_buyer_profile, get_current_user, require_buyer, require_farmer
from app.domain.enums import CropCycleStatus, ListingStatus
from app.models import (
    BuyerEnquiry,
    CropCycle,
    CropObservation,
    Expense,
    Farm,
    FarmActivity,
    MarketplaceListing,
    MarketplaceOrder,
    Notification,
    Recommendation,
    SavedListing,
    SoilReport,
    User,
)
from app.schemas.common import Message
from app.services.farm_service import cycle_economics

router = APIRouter(tags=["dashboard"])
OPEN_ENQ = ["open", "responded", "negotiating", "accepted"]
OPEN_ORDERS = ["pending_confirmation", "confirmed", "preparing", "dispatched", "delivered", "disputed"]


@router.get("/dashboard/farmer", response_model=dict)
def farmer_dashboard(user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    farms = db.query(Farm).filter(Farm.owner_id == user.id, Farm.archived_at.is_(None)).all()
    cycles = (db.query(CropCycle)
              .filter(CropCycle.owner_id == user.id,
                      CropCycle.status.in_([CropCycleStatus.PLANNED, CropCycleStatus.ACTIVE, CropCycleStatus.HARVESTED]))
              .order_by(CropCycle.created_at.desc()).all())
    today = date.today()
    upcoming = (db.query(FarmActivity)
                .filter(FarmActivity.owner_id == user.id, FarmActivity.status == "planned",
                        FarmActivity.scheduled_date <= today + timedelta(days=14))
                .order_by(FarmActivity.scheduled_date).limit(10).all())
    observations = (db.query(CropObservation).filter(CropObservation.owner_id == user.id)
                    .order_by(CropObservation.observed_on.desc()).limit(5).all())
    latest_soil = {}
    for f in farms:
        s = db.query(SoilReport).filter_by(owner_id=user.id, farm_id=f.id).order_by(SoilReport.tested_on.desc()).first()
        latest_soil[f.id] = {"id": s.id, "tested_on": s.tested_on, "ph": s.ph} if s else None
    total_actual = db.query(func.sum(Expense.amount)).filter(
        Expense.owner_id == user.id, Expense.kind == "actual",
        Expense.crop_cycle_id.in_([c.id for c in cycles] or [-1])).scalar()
    recs = (db.query(Recommendation).filter(Recommendation.owner_id == user.id, Recommendation.dismissed_at.is_(None))
            .order_by(Recommendation.created_at.desc()).limit(6).all())
    listings = db.query(MarketplaceListing).filter(MarketplaceListing.farmer_id == user.id).all()
    econ = {c.id: cycle_economics(db, c) for c in cycles}
    unread = db.query(Notification).filter(Notification.user_id == user.id, Notification.read_at.is_(None)).count()
    return {
        "profile": {"full_name": user.full_name, "preferred_language": user.preferred_language},
        "farms": [{"id": f.id, "name": f.name, "district": f.district, "area": f.area, "area_unit": f.area_unit,
                   "has_coordinates": f.latitude is not None, "latest_soil": latest_soil.get(f.id)} for f in farms],
        "active_crops": [
            {"id": c.id, "crop_name": c.crop_name, "variety_name": c.variety_name, "farm_id": c.farm_id,
             "status": c.status, "current_stage": c.current_stage, "sowing_date": c.sowing_date,
             "expected_harvest_date": c.expected_harvest_date, "harvest_readiness": c.harvest_readiness,
             "economics": {k: v for k, v in econ[c.id]["actual"].items()
                           if k in {"total_cost", "gross_revenue", "net_profit"}},
             "expected_revenue": econ[c.id]["estimated"]["expected_revenue"]}
            for c in cycles
        ],
        "upcoming_activities": [
            {"id": a.id, "title": a.title, "activity_type": a.activity_type, "scheduled_date": a.scheduled_date,
             "overdue": a.scheduled_date < today, "crop_cycle_id": a.crop_cycle_id}
            for a in upcoming
        ],
        "recent_observations": [
            {"id": o.id, "observed_on": o.observed_on, "type": o.observation_type, "name": o.pest_or_disease_name,
             "severity": o.severity, "crop_cycle_id": o.crop_cycle_id}
            for o in observations
        ],
        "open_season_actual_expenses": float(total_actual) if total_actual is not None else None,
        "recommendations": [
            {"id": r.id, "priority": r.priority, "category": r.category, "title": r.title, "basis": r.basis,
             "report_id": r.report_id, "created_at": r.created_at}
            for r in recs
        ],
        "marketplace": {
            "active_listings": sum(1 for l in listings if l.status == ListingStatus.ACTIVE),
            "open_enquiries": db.query(BuyerEnquiry).filter(BuyerEnquiry.farmer_id == user.id, BuyerEnquiry.status.in_(OPEN_ENQ)).count(),
            "open_orders": db.query(MarketplaceOrder).filter(MarketplaceOrder.farmer_id == user.id, MarketplaceOrder.status.in_(OPEN_ORDERS)).count(),
        },
        "unread_notifications": unread,
    }


@router.get("/dashboard/buyer", response_model=dict)
def buyer_dashboard(user: User = Depends(require_buyer), db: Session = Depends(get_db)):
    bp = get_buyer_profile(db, user)
    orders = dict(db.query(MarketplaceOrder.status, func.count(MarketplaceOrder.id))
                  .filter(MarketplaceOrder.buyer_id == user.id).group_by(MarketplaceOrder.status).all())
    completed_value = db.query(func.sum(MarketplaceOrder.total_amount)).filter(
        MarketplaceOrder.buyer_id == user.id, MarketplaceOrder.status == "completed").scalar()
    return {
        "business_name": bp.business_name,
        "verification_status": bp.verification_status,
        "preferred_commodities": bp.preferred_commodities,
        "saved_listings": db.query(SavedListing).filter_by(buyer_id=user.id).count(),
        "open_enquiries": db.query(BuyerEnquiry).filter(BuyerEnquiry.buyer_id == user.id, BuyerEnquiry.status.in_(OPEN_ENQ)).count(),
        "orders_by_status": orders,
        "completed_purchase_value": float(completed_value) if completed_value is not None else None,
        "unread_notifications": db.query(Notification).filter(Notification.user_id == user.id, Notification.read_at.is_(None)).count(),
    }


# ── Notifications ────────────────────────────────────────────────────────
@router.get("/notifications", response_model=list[dict])
def list_notifications(unread_only: bool = False, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(Notification).filter(Notification.user_id == user.id)
    if unread_only:
        q = q.filter(Notification.read_at.is_(None))
    return [
        {"id": n.id, "category": n.category, "title": n.title, "body": n.body, "link": n.link,
         "read_at": n.read_at, "created_at": n.created_at}
        for n in q.order_by(Notification.created_at.desc()).limit(200).all()
    ]


@router.post("/notifications/{nid}/read", response_model=Message)
def mark_read(nid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = db.query(Notification).filter_by(id=nid, user_id=user.id).first()
    if n is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    n.read_at = n.read_at or utcnow()
    db.commit()
    return Message(message="Marked as read")


@router.post("/notifications/read-all", response_model=Message)
def mark_all_read(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.query(Notification).filter(Notification.user_id == user.id, Notification.read_at.is_(None)).update(
        {Notification.read_at: utcnow()}, synchronize_session=False)
    db.commit()
    return Message(message="All notifications marked as read")


@router.post("/recommendations/{rid}/dismiss", response_model=Message)
def dismiss_recommendation(rid: int, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    r = db.query(Recommendation).filter_by(id=rid, owner_id=user.id).first()
    if r is None:
        raise HTTPException(status_code=404, detail="Recommendation not found")
    r.dismissed_at = utcnow()
    db.commit()
    return Message(message="Recommendation dismissed")
