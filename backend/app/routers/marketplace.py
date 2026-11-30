"""Digital Mandi: listings, enquiries, negotiation (offers) and orders.

All state transitions are validated by ``app.domain.marketplace``; listing quantity
buckets are updated in the same database transaction as the order change, using a
row lock on PostgreSQL to prevent overselling under concurrency.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.database import get_db, utcnow
from app.core.deps import get_buyer_profile, get_current_user, require_buyer, require_farmer, require_verified_buyer
from app.domain import marketplace as mk
from app.domain.enums import (
    CropCycleStatus,
    EnquiryStatus,
    ListingStatus,
    OfferStatus,
    OrderStatus,
    Role,
    VerificationStatus,
)
from app.domain.units import convert_mass, price_in_unit
from app.models import (
    BuyerEnquiry,
    BuyerProfile,
    CropSale,
    EnquiryMessage,
    Farm,
    MarketplaceListing,
    MarketplaceOrder,
    Offer,
    OrderStatusEvent,
    SavedListing,
    StoredFile,
    User,
)
from app.schemas.common import Message
from app.schemas.marketplace import (
    EnquiryAction,
    EnquiryCreate,
    EnquiryMessageIn,
    EnquiryOut,
    ListingCreate,
    ListingOut,
    ListingUpdate,
    OfferCreate,
    OfferOut,
    OfferRespond,
    OrderCreate,
    OrderOut,
    OrderUpdate,
)
from app.services.audit import audit, notify
from app.services.farm_service import cycle_availability, owned_cycle

router = APIRouter(prefix="/marketplace", tags=["marketplace"])


def _ledger(l: MarketplaceListing) -> mk.ListingLedger:
    return mk.ListingLedger(float(l.quantity_total), float(l.quantity_reserved), float(l.quantity_dispatched), float(l.quantity_sold))


def _store_ledger(l: MarketplaceListing, led: mk.ListingLedger) -> None:
    l.quantity_total, l.quantity_reserved = led.total, led.reserved
    l.quantity_dispatched, l.quantity_sold = led.dispatched, led.sold
    if led.remaining <= 1e-9 and l.status == ListingStatus.ACTIVE:
        l.status = ListingStatus.SOLD_OUT
    elif led.remaining > 1e-9 and l.status == ListingStatus.SOLD_OUT:
        l.status = ListingStatus.ACTIVE


def _transition_error(exc: mk.TransitionError) -> HTTPException:
    return HTTPException(status_code=409, detail=str(exc))


def _listing_out(db: Session, l: MarketplaceListing, viewer: User | None = None) -> ListingOut:
    out = ListingOut.model_validate(l)
    farmer = db.get(User, l.farmer_id)
    out.farmer_name = farmer.full_name if farmer else None
    if viewer and viewer.role == Role.BUYER:
        out.is_saved = db.query(SavedListing).filter_by(buyer_id=viewer.id, listing_id=l.id).first() is not None
    return out


def _lock_listing(db: Session, listing_id: int) -> MarketplaceListing:
    l = db.query(MarketplaceListing).filter(MarketplaceListing.id == listing_id).with_for_update().first()
    if l is None:
        raise HTTPException(status_code=404, detail="Listing not found")
    return l


def _check_listing_images(db: Session, user_id: int, ids: list[int]) -> None:
    for fid in ids:
        f = db.get(StoredFile, fid)
        if f is None or f.owner_id != user_id or f.related_type != "listing_image":
            raise HTTPException(status_code=422, detail="Listing images must be your own uploaded listing images")


# ── Listings ─────────────────────────────────────────────────────────────
@router.get("/listings", response_model=dict)
def browse_listings(
    commodity: str | None = Query(default=None, max_length=80),
    state: str | None = Query(default=None, max_length=80),
    district: str | None = Query(default=None, max_length=80),
    quality: str | None = Query(default=None, max_length=80),
    q: str | None = Query(default=None, max_length=100),
    min_quantity_kg: float | None = Query(default=None, ge=0),
    max_price_per_quintal: float | None = Query(default=None, ge=0),
    mine: bool = False,
    saved: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(MarketplaceListing)
    if mine:
        if user.role != Role.FARMER:
            raise HTTPException(status_code=403, detail="Only farmers have their own listings")
        query = query.filter(MarketplaceListing.farmer_id == user.id)
    else:
        query = query.filter(MarketplaceListing.status == ListingStatus.ACTIVE)
        if saved:
            ids = [s.listing_id for s in db.query(SavedListing).filter_by(buyer_id=user.id).all()]
            query = db.query(MarketplaceListing).filter(MarketplaceListing.id.in_(ids or [-1]))
    if commodity:
        query = query.filter(MarketplaceListing.commodity.ilike(f"%{commodity}%"))
    if state:
        query = query.filter(MarketplaceListing.state.ilike(state))
    if district:
        query = query.filter(MarketplaceListing.district.ilike(f"%{district}%"))
    if quality:
        query = query.filter(MarketplaceListing.quality_grade.ilike(f"%{quality}%"))
    if q:
        like = f"%{q}%"
        query = query.filter(or_(MarketplaceListing.title.ilike(like), MarketplaceListing.commodity.ilike(like),
                                 MarketplaceListing.variety.ilike(like), MarketplaceListing.description.ilike(like)))
    rows = query.order_by(MarketplaceListing.published_at.desc().nullslast(), MarketplaceListing.id.desc()).all()
    # Unit-aware filters are applied in Python because quantities/prices use different units.
    if min_quantity_kg is not None:
        rows = [r for r in rows if convert_mass(r.quantity_remaining, r.unit, "kg") >= min_quantity_kg]
    if max_price_per_quintal is not None:
        rows = [r for r in rows if price_in_unit(r.expected_price, r.price_unit, "quintal") <= max_price_per_quintal]
    total = len(rows)
    start = (page - 1) * page_size
    return {
        "items": [_listing_out(db, r, user) for r in rows[start:start + page_size]],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("/listings", response_model=ListingOut, status_code=201)
def create_listing(body: ListingCreate, request: Request, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    cycle = owned_cycle(db, body.crop_cycle_id, user.id, writable=True)
    if cycle.status in {CropCycleStatus.PLANNED, CropCycleStatus.ABANDONED}:
        raise HTTPException(status_code=422, detail="Listings can be created only for sown or harvested crops.")
    qty_kg = convert_mass(body.quantity_total, body.unit, "kg")
    avail = cycle_availability(db, cycle)
    if body.is_advance_sale:
        if not cycle.estimated_yield or not cycle.estimated_yield_unit:
            raise HTTPException(status_code=422, detail="Record an estimated yield for this crop before creating an advance-sale listing.")
        est_kg = convert_mass(float(cycle.estimated_yield), cycle.estimated_yield_unit, "kg")
        limit = est_kg - avail["listed_kg"] - avail["sold_off_platform_kg"] - avail["losses_kg"]
        if qty_kg - limit > 1e-6:
            raise HTTPException(status_code=409, detail=f"Advance sale exceeds your remaining estimated yield ({round(limit, 2)} kg).")
    elif qty_kg - avail["available_kg"] > 1e-6:
        raise HTTPException(
            status_code=409,
            detail=f"You can list at most {avail['available_kg']} kg: that is your recorded harvest not already listed, sold or lost. "
                   "Record your harvest first, or choose an advance-sale listing.",
        )
    if body.min_order_quantity and body.min_order_quantity > body.quantity_total:
        raise HTTPException(status_code=422, detail="Minimum order quantity cannot exceed the listed quantity")
    _check_listing_images(db, user.id, body.image_file_ids)
    farm = db.get(Farm, cycle.farm_id)
    listing = MarketplaceListing(
        farmer_id=user.id,
        crop_cycle_id=cycle.id,
        commodity=cycle.crop_name,
        variety=body.variety or cycle.variety_name,
        title=body.title,
        description=body.description,
        unit=body.unit,
        quantity_total=body.quantity_total,
        min_order_quantity=body.min_order_quantity,
        expected_price=body.expected_price,
        price_unit=body.price_unit,
        quality_grade=body.quality_grade,
        harvest_date=body.harvest_date,
        is_advance_sale=body.is_advance_sale,
        state=farm.state,
        district=farm.district,
        village=farm.village,
        image_file_ids=body.image_file_ids,
        status=ListingStatus.ACTIVE if body.publish else ListingStatus.DRAFT,
        published_at=utcnow() if body.publish else None,
    )
    db.add(listing)
    db.flush()
    audit(db, "listing.create", user.id, "listing", listing.id, request)
    db.commit()
    db.refresh(listing)
    return _listing_out(db, listing, user)


@router.get("/listings/{listing_id}", response_model=ListingOut)
def get_listing(listing_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    l = db.get(MarketplaceListing, listing_id)
    if l is None:
        raise HTTPException(status_code=404, detail="Listing not found")
    if l.farmer_id != user.id and user.role != Role.ADMIN and l.status not in {ListingStatus.ACTIVE, ListingStatus.SOLD_OUT}:
        # Buyers with an enquiry may still view the listing they negotiated on.
        if not db.query(BuyerEnquiry).filter_by(listing_id=l.id, buyer_id=user.id).first():
            raise HTTPException(status_code=404, detail="Listing not found")
    return _listing_out(db, l, user)


@router.put("/listings/{listing_id}", response_model=ListingOut)
def update_listing(listing_id: int, body: ListingUpdate, request: Request, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    l = _lock_listing(db, listing_id)
    if l.farmer_id != user.id:
        raise HTTPException(status_code=404, detail="Listing not found")
    if l.status == ListingStatus.REMOVED_BY_MODERATOR:
        raise HTTPException(status_code=409, detail="This listing was removed by a moderator.")
    data = body.model_dump(exclude_unset=True)
    if "quantity_total" in data:
        led = _ledger(l)
        try:
            led.set_total(data["quantity_total"])
        except mk.TransitionError as exc:
            raise _transition_error(exc)
        cycle = owned_cycle(db, l.crop_cycle_id, user.id)
        avail = cycle_availability(db, cycle, exclude_listing_id=l.id)
        if not l.is_advance_sale and convert_mass(led.total, l.unit, "kg") - avail["available_kg"] > 1e-6:
            raise HTTPException(status_code=409, detail=f"Only {avail['available_kg']} kg of harvest is available for this listing.")
        _store_ledger(l, led)
        data.pop("quantity_total")
    if "image_file_ids" in data and data["image_file_ids"] is not None:
        _check_listing_images(db, user.id, data["image_file_ids"])
    new_status = data.pop("status", None)
    for k, v in data.items():
        setattr(l, k, v)
    if new_status:
        if new_status == ListingStatus.ACTIVE:
            if l.quantity_remaining <= 0:
                raise HTTPException(status_code=409, detail="Nothing remains to sell on this listing.")
            l.published_at = l.published_at or utcnow()
        l.status = new_status
    audit(db, "listing.update", user.id, "listing", l.id, request, {"fields": sorted(body.model_dump(exclude_unset=True))})
    db.commit()
    db.refresh(l)
    return _listing_out(db, l, user)


@router.delete("/listings/{listing_id}", response_model=Message)
def deactivate_listing(listing_id: int, request: Request, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    l = _lock_listing(db, listing_id)
    if l.farmer_id != user.id:
        raise HTTPException(status_code=404, detail="Listing not found")
    l.status = ListingStatus.DEACTIVATED
    # Close open negotiations; existing orders continue to completion.
    for e in db.query(BuyerEnquiry).filter(BuyerEnquiry.listing_id == l.id, BuyerEnquiry.status.in_(mk.OPEN_ENQUIRY_STATES)).all():
        e.status = EnquiryStatus.REJECTED
        e.closed_reason = "Listing deactivated by farmer"
    audit(db, "listing.deactivate", user.id, "listing", l.id, request)
    db.commit()
    return Message(message="Listing deactivated. Existing orders are unaffected.")


@router.post("/listings/{listing_id}/save", response_model=Message)
def save_listing(listing_id: int, user: User = Depends(require_buyer), db: Session = Depends(get_db)):
    l = db.get(MarketplaceListing, listing_id)
    if l is None or l.status != ListingStatus.ACTIVE:
        raise HTTPException(status_code=404, detail="Listing not found")
    if not db.query(SavedListing).filter_by(buyer_id=user.id, listing_id=l.id).first():
        db.add(SavedListing(buyer_id=user.id, listing_id=l.id))
        db.commit()
    return Message(message="Listing saved")


@router.delete("/listings/{listing_id}/save", response_model=Message)
def unsave_listing(listing_id: int, user: User = Depends(require_buyer), db: Session = Depends(get_db)):
    db.query(SavedListing).filter_by(buyer_id=user.id, listing_id=listing_id).delete()
    db.commit()
    return Message(message="Listing removed from saved")


# ── Enquiries ────────────────────────────────────────────────────────────
def _participant_enquiry(db: Session, enquiry_id: int, user: User) -> tuple[BuyerEnquiry, str]:
    e = db.get(BuyerEnquiry, enquiry_id)
    if e is None or user.id not in {e.buyer_id, e.farmer_id}:
        raise HTTPException(status_code=404, detail="Enquiry not found")
    return e, ("buyer" if user.id == e.buyer_id else "farmer")


def _enquiry_out(db: Session, e: BuyerEnquiry, viewer: User) -> EnquiryOut:
    out = EnquiryOut.model_validate(e)
    l = db.get(MarketplaceListing, e.listing_id)
    out.listing_title = l.title if l else None
    out.listing_unit = l.unit if l else None
    out.commodity = l.commodity if l else None
    if viewer.id == e.farmer_id:
        bp = db.query(BuyerProfile).filter_by(user_id=e.buyer_id).first()
        out.counterparty_name = bp.business_name if bp else None
    else:
        f = db.get(User, e.farmer_id)
        out.counterparty_name = f.full_name if f else None
    order = db.query(MarketplaceOrder).filter_by(enquiry_id=e.id).first()
    out.order_id = order.id if order else None
    return out


@router.post("/enquiries", response_model=EnquiryOut, status_code=201)
def create_enquiry(body: EnquiryCreate, request: Request, user: User = Depends(require_verified_buyer), db: Session = Depends(get_db)):
    l = db.get(MarketplaceListing, body.listing_id)
    if l is None or l.status != ListingStatus.ACTIVE:
        raise HTTPException(status_code=404, detail="Listing not available")
    if body.quantity_requested - l.quantity_remaining > 1e-9:
        raise HTTPException(status_code=409, detail=f"Only {l.quantity_remaining} {l.unit} is available.")
    if l.min_order_quantity and body.quantity_requested + 1e-9 < float(l.min_order_quantity):
        raise HTTPException(status_code=422, detail=f"Minimum order is {l.min_order_quantity} {l.unit}.")
    existing = db.query(BuyerEnquiry).filter(
        BuyerEnquiry.listing_id == l.id, BuyerEnquiry.buyer_id == user.id,
        BuyerEnquiry.status.in_([*mk.OPEN_ENQUIRY_STATES, EnquiryStatus.ACCEPTED]),
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="You already have an open enquiry on this listing.")
    e = BuyerEnquiry(listing_id=l.id, buyer_id=user.id, farmer_id=l.farmer_id,
                     quantity_requested=body.quantity_requested, message=body.message)
    db.add(e)
    db.flush()
    farmer = db.get(User, l.farmer_id)
    bp = get_buyer_profile(db, user)
    notify(db, farmer, "marketplace", "New buyer enquiry",
           f"{bp.business_name} enquired about {body.quantity_requested} {l.unit} of {l.commodity}.",
           f"/farmer/mandi/enquiries/{e.id}", email_pref="email_marketplace")
    audit(db, "enquiry.create", user.id, "enquiry", e.id, request)
    db.commit()
    db.refresh(e)
    return _enquiry_out(db, e, user)


@router.get("/enquiries", response_model=list[EnquiryOut])
def list_enquiries(status: str | None = None, listing_id: int | None = None,
                   user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == Role.FARMER:
        q = db.query(BuyerEnquiry).filter(BuyerEnquiry.farmer_id == user.id)
    elif user.role == Role.BUYER:
        q = db.query(BuyerEnquiry).filter(BuyerEnquiry.buyer_id == user.id)
    else:
        raise HTTPException(status_code=403, detail="Not available for this role")
    if status:
        q = q.filter(BuyerEnquiry.status.in_(status.split(",")))
    if listing_id:
        q = q.filter(BuyerEnquiry.listing_id == listing_id)
    return [_enquiry_out(db, e, user) for e in q.order_by(BuyerEnquiry.updated_at.desc()).all()]


@router.get("/enquiries/{enquiry_id}", response_model=EnquiryOut)
def get_enquiry(enquiry_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    e, _ = _participant_enquiry(db, enquiry_id, user)
    return _enquiry_out(db, e, user)


@router.post("/enquiries/{enquiry_id}/messages", response_model=EnquiryOut)
def post_message(enquiry_id: int, body: EnquiryMessageIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    e, role = _participant_enquiry(db, enquiry_id, user)
    if e.status not in {*mk.OPEN_ENQUIRY_STATES, EnquiryStatus.ACCEPTED}:
        raise HTTPException(status_code=409, detail="This enquiry is closed.")
    db.add(EnquiryMessage(enquiry_id=e.id, sender_id=user.id, body=body.body))
    if role == "farmer" and e.status == EnquiryStatus.OPEN:
        e.status = EnquiryStatus.RESPONDED
    e.updated_at = utcnow()
    other = db.get(User, e.buyer_id if role == "farmer" else e.farmer_id)
    link = f"/buyer/enquiries/{e.id}" if role == "farmer" else f"/farmer/mandi/enquiries/{e.id}"
    notify(db, other, "marketplace", "New message on enquiry", body.body[:200], link)
    db.commit()
    db.refresh(e)
    return _enquiry_out(db, e, user)


@router.post("/enquiries/{enquiry_id}/action", response_model=EnquiryOut)
def enquiry_action(enquiry_id: int, body: EnquiryAction, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    e, role = _participant_enquiry(db, enquiry_id, user)
    target = EnquiryStatus.REJECTED if body.action == "reject" else EnquiryStatus.WITHDRAWN
    try:
        mk.check_enquiry_transition(e.status, target, role)
    except mk.TransitionError as exc:
        raise _transition_error(exc)
    e.status = target
    e.closed_reason = body.reason
    for o in e.offers:
        if o.status == OfferStatus.PENDING:
            o.status = OfferStatus.WITHDRAWN if role == "buyer" else OfferStatus.REJECTED
    other = db.get(User, e.buyer_id if role == "farmer" else e.farmer_id)
    notify(db, other, "marketplace", f"Enquiry {target}", body.reason or f"The enquiry was {target}.",
           f"/buyer/enquiries/{e.id}" if role == "farmer" else f"/farmer/mandi/enquiries/{e.id}")
    db.commit()
    db.refresh(e)
    return _enquiry_out(db, e, user)


# ── Offers / negotiation ─────────────────────────────────────────────────
@router.post("/offers", response_model=OfferOut, status_code=201)
def create_offer(body: OfferCreate, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    e, role = _participant_enquiry(db, body.enquiry_id, user)
    if role == "buyer":
        bp = get_buyer_profile(db, user)
        if bp.verification_status != VerificationStatus.APPROVED:
            raise HTTPException(status_code=403, detail="Your buyer account must be verified to make offers.")
    if e.status not in mk.OPEN_ENQUIRY_STATES:
        raise HTTPException(status_code=409, detail="Offers can be made only on open enquiries.")
    l = db.get(MarketplaceListing, e.listing_id)
    if l.status != ListingStatus.ACTIVE:
        raise HTTPException(status_code=409, detail="The listing is no longer active.")
    if body.quantity - l.quantity_remaining > 1e-9:
        raise HTTPException(status_code=409, detail=f"Only {l.quantity_remaining} {l.unit} is available.")
    parent = None
    for o in e.offers:
        if o.status == OfferStatus.PENDING:
            if o.proposed_by_id == user.id:
                o.status = OfferStatus.WITHDRAWN
            else:
                o.status = OfferStatus.COUNTERED
                parent = o.id
            o.responded_at = utcnow()
    offer = Offer(enquiry_id=e.id, proposed_by_id=user.id, proposer_role=role, quantity=body.quantity,
                  price_per_unit=body.price_per_unit, price_unit=body.price_unit,
                  delivery_terms=body.delivery_terms, parent_offer_id=parent)
    db.add(offer)
    e.status = EnquiryStatus.NEGOTIATING
    e.updated_at = utcnow()
    other = db.get(User, e.farmer_id if role == "buyer" else e.buyer_id)
    notify(db, other, "marketplace", "New offer received",
           f"Offer: {body.quantity} {l.unit} at Rs {body.price_per_unit}/{body.price_unit}.",
           f"/farmer/mandi/enquiries/{e.id}" if role == "buyer" else f"/buyer/enquiries/{e.id}",
           email_pref="email_marketplace")
    db.flush()
    audit(db, "offer.create", user.id, "offer", offer.id, request)
    db.commit()
    db.refresh(offer)
    return offer


@router.post("/offers/{offer_id}/respond", response_model=OfferOut)
def respond_offer(offer_id: int, body: OfferRespond, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    offer = db.get(Offer, offer_id)
    if offer is None:
        raise HTTPException(status_code=404, detail="Offer not found")
    e, role = _participant_enquiry(db, offer.enquiry_id, user)
    if offer.status != OfferStatus.PENDING:
        raise HTTPException(status_code=409, detail=f"This offer is already {offer.status}.")
    if body.action == "withdraw":
        if offer.proposed_by_id != user.id:
            raise HTTPException(status_code=403, detail="Only the proposer can withdraw an offer.")
        offer.status = OfferStatus.WITHDRAWN
    else:
        if offer.proposed_by_id == user.id:
            raise HTTPException(status_code=403, detail="You cannot respond to your own offer.")
        if body.action == "accept":
            if role == "buyer":
                bp = get_buyer_profile(db, user)
                if bp.verification_status != VerificationStatus.APPROVED:
                    raise HTTPException(status_code=403, detail="Your buyer account must be verified.")
            l = db.get(MarketplaceListing, e.listing_id)
            if l.status != ListingStatus.ACTIVE or float(offer.quantity) - l.quantity_remaining > 1e-9:
                raise HTTPException(status_code=409, detail="The listing no longer has enough quantity for this offer.")
            try:
                mk.check_enquiry_transition(e.status, EnquiryStatus.ACCEPTED, role)
            except mk.TransitionError as exc:
                raise _transition_error(exc)
            offer.status = OfferStatus.ACCEPTED
            e.status = EnquiryStatus.ACCEPTED
        else:
            offer.status = OfferStatus.REJECTED
    offer.responded_at = utcnow()
    e.updated_at = utcnow()
    other = db.get(User, offer.proposed_by_id if offer.proposed_by_id != user.id else (e.farmer_id if role == "buyer" else e.buyer_id))
    notify(db, other, "marketplace", f"Offer {offer.status}", f"Your offer of Rs {offer.price_per_unit}/{offer.price_unit} was {offer.status}.",
           f"/farmer/mandi/enquiries/{e.id}" if other.id == e.farmer_id else f"/buyer/enquiries/{e.id}",
           email_pref="email_marketplace")
    audit(db, f"offer.{body.action}", user.id, "offer", offer.id, request)
    db.commit()
    db.refresh(offer)
    return offer


# ── Orders ───────────────────────────────────────────────────────────────
def _order_out(db: Session, o: MarketplaceOrder, viewer: User) -> OrderOut:
    out = OrderOut.model_validate(o)
    role = "admin" if viewer.role == Role.ADMIN else ("buyer" if viewer.id == o.buyer_id else "farmer")
    out.allowed_actions = mk.allowed_order_actions(o.status, role)
    # Contact details are shared only once the farmer has confirmed the order.
    share_contact = o.status not in {OrderStatus.PENDING_CONFIRMATION, OrderStatus.CANCELLED}
    if role in {"buyer", "admin"}:
        f = db.get(User, o.farmer_id)
        out.counterparty = {"role": "farmer", "name": f.full_name if f else None}
        if share_contact and f:
            out.counterparty.update({"mobile": f.mobile, "email": f.email})
    if role in {"farmer", "admin"}:
        b = db.get(User, o.buyer_id)
        bp = db.query(BuyerProfile).filter_by(user_id=o.buyer_id).first()
        info = {"role": "buyer", "name": bp.business_name if bp else None, "contact_person": bp.contact_person if bp else None}
        if share_contact and b:
            info.update({"mobile": b.mobile, "email": b.email})
        out.counterparty = info if role == "farmer" else {"farmer": out.counterparty, "buyer": info}
    return out


def _get_order(db: Session, order_id: int, user: User, lock: bool = False) -> tuple[MarketplaceOrder, str]:
    q = db.query(MarketplaceOrder).filter(MarketplaceOrder.id == order_id)
    if lock:
        q = q.with_for_update()
    o = q.first()
    if o is None:
        raise HTTPException(status_code=404, detail="Order not found")
    if user.role == Role.ADMIN:
        return o, "admin"
    if user.id == o.buyer_id:
        return o, "buyer"
    if user.id == o.farmer_id:
        return o, "farmer"
    raise HTTPException(status_code=404, detail="Order not found")


@router.post("/orders", response_model=OrderOut, status_code=201)
def create_order(body: OrderCreate, request: Request, user: User = Depends(require_verified_buyer), db: Session = Depends(get_db)):
    offer = db.get(Offer, body.offer_id)
    if offer is None:
        raise HTTPException(status_code=404, detail="Offer not found")
    e = db.get(BuyerEnquiry, offer.enquiry_id)
    if e is None or e.buyer_id != user.id:
        raise HTTPException(status_code=404, detail="Offer not found")
    if offer.status != OfferStatus.ACCEPTED or e.status != EnquiryStatus.ACCEPTED:
        raise HTTPException(status_code=409, detail="An order can be placed only from an accepted offer.")
    if db.query(MarketplaceOrder).filter_by(offer_id=offer.id).first():
        raise HTTPException(status_code=409, detail="An order already exists for this offer.")
    l = _lock_listing(db, e.listing_id)
    led = _ledger(l)
    try:
        led.reserve(float(offer.quantity))
    except mk.TransitionError as exc:
        raise _transition_error(exc)
    _store_ledger(l, led)
    total = round(float(offer.quantity) * price_in_unit(float(offer.price_per_unit), offer.price_unit, l.unit), 2)
    order = MarketplaceOrder(
        listing_id=l.id, enquiry_id=e.id, offer_id=offer.id, buyer_id=user.id, farmer_id=l.farmer_id,
        crop_cycle_id=l.crop_cycle_id, commodity=l.commodity, quantity=offer.quantity, unit=l.unit,
        price_per_unit=offer.price_per_unit, price_unit=offer.price_unit, total_amount=total,
        delivery_address=body.delivery_address, expected_delivery_date=body.expected_delivery_date,
    )
    db.add(order)
    db.flush()
    db.add(OrderStatusEvent(order_id=order.id, from_status=None, to_status=OrderStatus.PENDING_CONFIRMATION, actor_id=user.id))
    e.status = EnquiryStatus.ORDERED
    farmer = db.get(User, l.farmer_id)
    notify(db, farmer, "marketplace", "New order awaiting confirmation",
           f"Order #{order.id}: {offer.quantity} {l.unit} of {l.commodity}, total Rs {total}.",
           f"/farmer/mandi/orders/{order.id}", email_pref="email_marketplace")
    audit(db, "order.create", user.id, "order", order.id, request)
    db.commit()
    db.refresh(order)
    return _order_out(db, order, user)


@router.get("/orders", response_model=list[OrderOut])
def list_orders(status: str | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(MarketplaceOrder)
    if user.role == Role.FARMER:
        q = q.filter(MarketplaceOrder.farmer_id == user.id)
    elif user.role == Role.BUYER:
        q = q.filter(MarketplaceOrder.buyer_id == user.id)
    if status:
        q = q.filter(MarketplaceOrder.status.in_(status.split(",")))
    return [_order_out(db, o, user) for o in q.order_by(MarketplaceOrder.created_at.desc()).all()]


@router.get("/orders/{order_id}", response_model=OrderOut)
def get_order(order_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    o, _ = _get_order(db, order_id, user)
    return _order_out(db, o, user)


@router.patch("/orders/{order_id}", response_model=OrderOut)
def update_order(order_id: int, body: OrderUpdate, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    o, role = _get_order(db, order_id, user, lock=True)
    if body.payment_status:
        expected_role = "buyer" if body.payment_status == "reported_by_buyer" else "farmer"
        if role != expected_role:
            raise HTTPException(status_code=403, detail="You cannot set this payment status.")
        o.payment_status = body.payment_status
    if body.tracking_note is not None:
        if role != "farmer":
            raise HTTPException(status_code=403, detail="Only the farmer can update tracking notes.")
        o.tracking_note = body.tracking_note
    if body.status and body.status != o.status:
        try:
            mk.check_order_transition(o.status, body.status, role)
        except mk.TransitionError as exc:
            raise _transition_error(exc)
        if body.status in {OrderStatus.CANCELLED, OrderStatus.DISPUTED} and not body.note:
            raise HTTPException(status_code=422, detail="Please give a reason.")
        l = _lock_listing(db, o.listing_id)
        led = _ledger(l)
        try:
            mk.apply_order_ledger(led, o.status, body.status, float(o.quantity))
        except mk.TransitionError as exc:
            raise _transition_error(exc)
        _store_ledger(l, led)
        previous = o.status
        o.status = body.status
        if body.status == OrderStatus.CANCELLED:
            o.cancel_reason = body.note
        if body.status == OrderStatus.DISPUTED:
            o.dispute_reason = body.note
        if body.status == OrderStatus.COMPLETED:
            bp = db.query(BuyerProfile).filter_by(user_id=o.buyer_id).first()
            db.add(CropSale(
                owner_id=o.farmer_id, crop_cycle_id=o.crop_cycle_id, sold_on=utcnow().date(),
                quantity=o.quantity, unit=o.unit,
                price_per_unit=round(price_in_unit(float(o.price_per_unit), o.price_unit, o.unit), 2),
                buyer_name=bp.business_name if bp else None,
                channel="digital_mandi", marketplace_order_id=o.id,
            ))
        db.add(OrderStatusEvent(order_id=o.id, from_status=previous, to_status=body.status, actor_id=user.id, note=body.note))
        for uid in {o.buyer_id, o.farmer_id} - {user.id}:
            other = db.get(User, uid)
            link = f"/farmer/mandi/orders/{o.id}" if uid == o.farmer_id else f"/buyer/orders/{o.id}"
            notify(db, other, "marketplace", f"Order #{o.id} is now {body.status.replace('_', ' ')}",
                   body.note or f"Order #{o.id} moved from {previous} to {body.status}.", link, email_pref="email_marketplace")
        audit(db, "order.transition", user.id, "order", o.id, request, {"from": previous, "to": body.status})
    db.commit()
    db.refresh(o)
    return _order_out(db, o, user)
